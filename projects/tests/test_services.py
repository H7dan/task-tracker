from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from audit.models import AuditEvent
from projects import services
from projects.models import MembershipRole, Project

Role = MembershipRole.Role
EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


def roles_of(membership):
    return set(membership.roles.values_list("role", flat=True))


def close(project):
    project.closed_at = timezone.now()
    project.save()


# --- create_project ---


def test_create_project_makes_creator_owner_and_admin(make_user):
    alice = make_user("alice")

    project = services.create_project(actor=alice, name="Apollo", description="Moon")

    assert project.created_by == alice
    assert project.owner == alice
    membership = project.memberships.get()
    assert membership.user == alice
    assert membership.status == "active"
    assert roles_of(membership) == {Role.PROJECT_ADMIN, Role.MANAGER, Role.TASK_CREATOR}
    assert membership.number == 1


def test_create_project_records_event(make_user):
    alice = make_user("alice")

    project = services.create_project(actor=alice, name="Apollo")

    event = AuditEvent.objects.get(project=project)
    assert event.event_type == EventType.PROJECT_CREATED
    assert event.actor == alice
    assert event.target_type == "projects.project"
    assert event.changes["name"] == "Apollo"
    assert set(event.changes["roles"]) == {"project_admin", "manager", "task_creator"}


def test_create_project_rolls_back_when_audit_fails(make_user, monkeypatch):
    def broken_record_event(*args, **kwargs):
        raise RuntimeError("audit failed")

    monkeypatch.setattr(services, "record_event", broken_record_event)

    with pytest.raises(RuntimeError):
        services.create_project(actor=make_user("alice"), name="Apollo")

    assert not Project.objects.exists()


def test_create_project_rejects_blank_name(make_user):
    with pytest.raises(ValidationError):
        services.create_project(actor=make_user("alice"), name="   ")


# --- update_project ---


def test_update_project_records_only_changed_fields(make_project):
    project = make_project(name="Apollo")

    services.update_project(actor=project.owner, project=project, name="Artemis", description="")

    project.refresh_from_db()
    assert project.name == "Artemis"
    event = AuditEvent.objects.get(event_type=EventType.PROJECT_UPDATED)
    assert event.changes == {"name": {"old": "Apollo", "new": "Artemis"}}


def test_update_project_without_changes_records_nothing(make_project):
    project = make_project(name="Apollo")

    services.update_project(actor=project.owner, project=project, name="Apollo", description="")

    assert not AuditEvent.objects.filter(event_type=EventType.PROJECT_UPDATED).exists()


def test_update_project_requires_edit_settings(make_project, make_user, add_member):
    project = make_project()
    manager = make_user("bob")
    add_member(project, manager, Role.MANAGER)

    with pytest.raises(PermissionDenied):
        services.update_project(actor=manager, project=project, name="X", description="")


def test_update_project_rejects_closed_project(make_project):
    project = make_project()
    close(project)

    with pytest.raises(ValidationError):
        services.update_project(actor=project.owner, project=project, name="X", description="")


# --- assign_role / revoke_role ---


def test_assign_role_adds_role_and_records_event(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"))

    services.assign_role(actor=project.owner, membership=membership, role=Role.DEVELOPER)

    assert roles_of(membership) == {Role.DEVELOPER}
    event = AuditEvent.objects.get(event_type=EventType.ROLE_ASSIGNED)
    assert event.affected_user == membership.user
    assert event.target_id == membership.pk
    assert event.changes == {"role": "developer"}


def test_assign_role_rejects_role_already_held(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"), Role.DEVELOPER)

    with pytest.raises(ValidationError):
        services.assign_role(actor=project.owner, membership=membership, role=Role.DEVELOPER)


def test_assign_role_requires_manage_roles(make_project, make_user, add_member):
    project = make_project()
    manager = make_user("bob")
    add_member(project, manager, Role.MANAGER)
    target = add_member(project, make_user("carol"))

    with pytest.raises(PermissionDenied):
        services.assign_role(actor=manager, membership=target, role=Role.DEVELOPER)


def test_assign_role_rejects_inactive_membership(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"))
    membership.status, membership.removed_at = "removed", timezone.now()
    membership.save()

    with pytest.raises(ValidationError):
        services.assign_role(actor=project.owner, membership=membership, role=Role.DEVELOPER)


def test_assign_role_rejects_closed_project(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"))
    close(project)

    with pytest.raises(ValidationError):
        services.assign_role(actor=project.owner, membership=membership, role=Role.DEVELOPER)


def test_revoke_role_removes_role_and_records_event(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"), Role.DEVELOPER, Role.TESTER)

    services.revoke_role(actor=project.owner, membership=membership, role=Role.DEVELOPER)

    assert roles_of(membership) == {Role.TESTER}
    event = AuditEvent.objects.get(event_type=EventType.ROLE_REVOKED)
    assert event.affected_user == membership.user
    assert event.changes == {"role": "developer", "released_task_ids": []}


def test_revoke_role_rejects_role_not_held(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"))

    with pytest.raises(ValidationError):
        services.revoke_role(actor=project.owner, membership=membership, role=Role.DEVELOPER)


def test_role_errors_name_member_label_and_role_label(make_project, make_user, add_member):
    project = make_project()
    unnamed = add_member(project, make_user("bob"), Role.DEVELOPER)
    named = add_member(project, make_user("carol", first_name="Carol"))

    label = f"Member {unnamed.number}"
    with pytest.raises(ValidationError, match=f"{label} already has the Developer role"):
        services.assign_role(actor=project.owner, membership=unnamed, role=Role.DEVELOPER)
    with pytest.raises(ValidationError, match="Carol does not have the Project Admin role"):
        services.revoke_role(actor=project.owner, membership=named, role=Role.PROJECT_ADMIN)


def test_owner_cannot_lose_project_admin(make_project):
    project = make_project()
    membership = project.memberships.get()

    with pytest.raises(ValidationError):
        services.revoke_role(actor=project.owner, membership=membership, role=Role.PROJECT_ADMIN)

    assert Role.PROJECT_ADMIN in roles_of(membership)


def test_admin_can_revoke_own_project_admin(make_project, make_user, add_member):
    project = make_project()
    admin = add_member(project, make_user("bob"), Role.PROJECT_ADMIN)

    services.revoke_role(actor=admin.user, membership=admin, role=Role.PROJECT_ADMIN)

    assert roles_of(admin) == set()


# --- invite_member / revoke_invitation / accept_invitation ---


def expire(invitation):
    invitation.expires_at = timezone.now() - timedelta(seconds=1)
    invitation.save()


def test_invite_member_creates_pending_invitation(make_project, make_user):
    project, bob = make_project(), make_user("bob")

    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code.lower()
    )

    assert invitation.user == bob
    assert invitation.invited_by == project.owner
    assert invitation.is_pending
    assert invitation.expires_at - invitation.created_at == pytest.approx(
        services.INVITATION_LIFETIME, abs=timedelta(seconds=5)
    )
    event = AuditEvent.objects.get(event_type=EventType.INVITATION_CREATED)
    assert event.affected_user == bob
    assert event.target_type == "projects.projectinvitation"
    assert event.changes == {"expires_at": invitation.expires_at.isoformat()}


def test_invite_member_emails_the_invitee_with_the_inviters_name(
    make_project, make_user, mailoutbox, django_capture_on_commit_callbacks
):
    owner = make_user("owner", first_name="Ann", last_name="Lee")
    project = make_project(owner=owner)
    bob = make_user("bob", email="bob@example.com", email_verified_at=timezone.now())

    with django_capture_on_commit_callbacks(execute=True):
        invitation = services.invite_member(
            actor=owner, project=project, account_code=bob.account_code
        )

    [mail] = mailoutbox
    assert mail.to == ["bob@example.com"]
    assert mail.subject == "Invitation to Apollo"
    assert "Ann Lee invited you to the project Apollo." in mail.body
    assert invitation.expires_at.strftime("%d %b %Y, %H:%M UTC").lstrip("0") in mail.body
    assert "http://127.0.0.1:8000/invitations/" in mail.body


def test_invitation_email_without_inviters_name(make_project, make_user):
    project = make_project()  # the owner has no name
    bob = make_user("bob", email="bob@example.com", email_verified_at=timezone.now())

    services.invite_member(actor=project.owner, project=project, account_code=bob.account_code)

    email = bob.outgoing_emails.get()
    assert email.kind == "invitation"
    assert "You were invited to the project Apollo." in email.text_body


def test_invite_member_requires_manage_members(make_project, make_user, add_member):
    project = make_project()
    manager = make_user("bob")
    add_member(project, manager, Role.MANAGER)

    with pytest.raises(PermissionDenied):
        services.invite_member(
            actor=manager, project=project, account_code=make_user("carol").account_code
        )


def test_invite_member_rejects_unknown_code(make_project):
    project = make_project()

    with pytest.raises(ValidationError, match="No account"):
        services.invite_member(actor=project.owner, project=project, account_code="AAAAA-AAAAA")


def test_invite_member_rejects_active_member(make_project, make_user, add_member):
    project, bob = make_project(), make_user("bob")
    add_member(project, bob)

    with pytest.raises(ValidationError, match="already a member"):
        services.invite_member(actor=project.owner, project=project, account_code=bob.account_code)


def test_invite_member_names_active_member_by_member_label(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"))

    with pytest.raises(ValidationError, match=f"Member {membership.number} is already a member"):
        services.invite_member(
            actor=project.owner, project=project, account_code=membership.user.account_code
        )


def test_invite_member_rejects_second_pending_invitation(make_project, make_user):
    project, bob = make_project(), make_user("bob")
    services.invite_member(actor=project.owner, project=project, account_code=bob.account_code)

    with pytest.raises(ValidationError, match="pending invitation"):
        services.invite_member(actor=project.owner, project=project, account_code=bob.account_code)


def test_invite_member_revokes_expired_open_invitation(make_project, make_user):
    project, bob = make_project(), make_user("bob")
    old = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )
    expire(old)

    new = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )

    old.refresh_from_db()
    assert old.revoked_at is not None
    assert new.is_pending
    event = AuditEvent.objects.get(event_type=EventType.INVITATION_REVOKED)
    assert event.target_id == old.pk
    assert event.actor == project.owner
    assert event.affected_user == bob


def test_invite_member_rejects_closed_project(make_project, make_user):
    project = make_project()
    close(project)

    with pytest.raises(ValidationError):
        services.invite_member(
            actor=project.owner, project=project, account_code=make_user("bob").account_code
        )


def test_revoke_invitation_records_event(make_project, make_user):
    project, bob = make_project(), make_user("bob")
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )

    services.revoke_invitation(actor=project.owner, invitation=invitation)

    invitation.refresh_from_db()
    assert invitation.revoked_at is not None
    event = AuditEvent.objects.get(event_type=EventType.INVITATION_REVOKED)
    assert event.affected_user == bob


def test_revoke_invitation_requires_manage_members(make_project, make_user, add_member):
    project = make_project()
    manager = make_user("bob")
    add_member(project, manager, Role.MANAGER)
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=make_user("carol").account_code
    )

    with pytest.raises(PermissionDenied):
        services.revoke_invitation(actor=manager, invitation=invitation)


def test_revoke_invitation_rejects_expired_invitation(make_project, make_user):
    project = make_project()
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=make_user("bob").account_code
    )
    expire(invitation)

    with pytest.raises(ValidationError):
        services.revoke_invitation(actor=project.owner, invitation=invitation)


def test_accept_invitation_creates_membership_without_roles(make_project, make_user):
    project, bob = make_project(), make_user("bob")
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )

    membership = services.accept_invitation(actor=bob, invitation=invitation)

    assert membership.user == bob
    assert membership.status == "active"
    assert roles_of(membership) == set()
    invitation.refresh_from_db()
    assert invitation.accepted_at is not None
    events = AuditEvent.objects.filter(affected_user=bob).order_by("pk")
    assert [e.event_type for e in events] == [
        EventType.INVITATION_CREATED,
        EventType.INVITATION_ACCEPTED,
        EventType.MEMBERSHIP_ACTIVATED,
    ]
    assert events.last().changes == {"reactivated": False}


def test_accept_invitation_reactivates_removed_membership(make_project, make_user, add_member):
    project, bob = make_project(), make_user("bob")
    old = add_member(project, bob, Role.DEVELOPER)
    # Step 1.7 removes members through a service; here the state is set directly.
    old.roles.all().delete()
    old.status, old.removed_at = "removed", timezone.now()
    old.save()
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )

    membership = services.accept_invitation(actor=bob, invitation=invitation)

    assert membership.pk == old.pk
    assert membership.status == "active"
    assert membership.removed_at is None
    assert roles_of(membership) == set()
    event = AuditEvent.objects.get(event_type=EventType.MEMBERSHIP_ACTIVATED)
    assert event.changes == {"reactivated": True}


def join(project, user):
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=user.account_code
    )
    return services.accept_invitation(actor=user, invitation=invitation)


def test_member_numbers_follow_joining_order(make_project, make_user):
    project = make_project()

    bob = join(project, make_user("bob"))
    carol = join(project, make_user("carol"))

    assert project.memberships.get(user=project.owner).number == 1
    assert (bob.number, carol.number) == (2, 3)


def test_member_numbers_are_per_project(make_project, make_user):
    alice = make_user("alice")
    first, second = make_project(owner=alice), make_project(name="Gemini")

    assert join(second, make_user("bob")).number == 2
    assert join(first, make_user("carol")).number == 2


def test_rejoining_keeps_number_and_numbers_are_not_reused(make_project, make_user):
    project = make_project()
    bob = make_user("bob")
    membership = join(project, bob)
    services.remove_member(actor=project.owner, membership=membership)

    carol = join(project, make_user("carol"))
    rejoined = join(project, bob)

    assert carol.number == 3
    assert rejoined.number == 2


def test_only_invited_user_can_accept(make_project, make_user):
    project = make_project()
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=make_user("bob").account_code
    )

    with pytest.raises(PermissionDenied):
        services.accept_invitation(actor=make_user("carol"), invitation=invitation)


@pytest.mark.parametrize("state", ["expired", "revoked", "accepted"])
def test_accept_invitation_rejects_non_pending(make_project, make_user, state):
    project, bob = make_project(), make_user("bob")
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )
    if state == "expired":
        expire(invitation)
    elif state == "revoked":
        services.revoke_invitation(actor=project.owner, invitation=invitation)
    else:
        services.accept_invitation(actor=bob, invitation=invitation)

    with pytest.raises(ValidationError):
        services.accept_invitation(actor=bob, invitation=invitation)


def test_accept_invitation_rejects_closed_project(make_project, make_user):
    project, bob = make_project(), make_user("bob")
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )
    close(project)

    with pytest.raises(ValidationError):
        services.accept_invitation(actor=bob, invitation=invitation)


def test_accept_invitation_rolls_back_when_audit_fails(make_project, make_user, monkeypatch):
    project, bob = make_project(), make_user("bob")
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )
    monkeypatch.setattr(services, "record_event", lambda *a, **k: 1 / 0)

    with pytest.raises(ZeroDivisionError):
        services.accept_invitation(actor=bob, invitation=invitation)

    invitation.refresh_from_db()
    assert invitation.accepted_at is None
    assert not project.memberships.filter(user=bob).exists()
