"""Member removal, leaving, role revocation with release, closing, and ownership (step 1.7)."""

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from audit.models import AuditEvent
from projects import services
from projects.models import MembershipRole
from tasks.models import Task

Role = MembershipRole.Role
Status = Task.Status
EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


@pytest.fixture
def project(make_project):
    return make_project()


@pytest.fixture
def dev(project, make_user, add_member):
    """A developer with an In progress task."""
    membership = add_member(project, make_user("dev"), Role.DEVELOPER)
    user = membership.user
    membership.task = Task.objects.create(
        project=project,
        created_by=project.owner,
        status=Status.IN_PROGRESS,
        assignee=user,
        developer=user,
    )
    return membership


def close(project):
    project.closed_at = timezone.now()
    project.save()


def owner_membership(project):
    return project.memberships.get(user=project.owner)


# --- remove_member ---


def test_remove_member_releases_tasks_and_records_event(project, dev):
    released = services.remove_member(actor=project.owner, membership=dev)

    dev.refresh_from_db()
    dev.task.refresh_from_db()
    assert dev.status == "removed"
    assert dev.removed_at is not None
    assert not dev.roles.exists()
    assert released == [dev.task]
    assert (dev.task.status, dev.task.assignee) == (Status.TODO, None)
    event = AuditEvent.objects.get(event_type=EventType.MEMBERSHIP_REMOVED)
    assert event.affected_user == dev.user
    assert event.changes == {"released_task_ids": [dev.task.pk]}
    release_event = AuditEvent.objects.get(event_type=EventType.TASK_STATUS_CHANGED)
    assert release_event.changes["comment"] == "Released: member removed"


def test_remove_member_requires_manage_members(project, dev, make_user, add_member):
    manager = add_member(project, make_user("manager"), Role.MANAGER).user

    with pytest.raises(PermissionDenied):
        services.remove_member(actor=manager, membership=dev)


def test_owner_cannot_be_removed(project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user

    with pytest.raises(ValidationError):
        services.remove_member(actor=admin, membership=owner_membership(project))


def test_removed_member_cannot_be_removed_again(project, dev):
    services.remove_member(actor=project.owner, membership=dev)

    with pytest.raises(ValidationError):
        services.remove_member(actor=project.owner, membership=dev)


def test_remove_member_rejected_in_closed_project(project, dev):
    close(project)

    with pytest.raises(ValidationError):
        services.remove_member(actor=project.owner, membership=dev)


# --- leave_project ---


def test_leave_project_releases_tasks_and_records_event(project, dev):
    released = services.leave_project(actor=dev.user, project=project)

    dev.refresh_from_db()
    assert dev.status == "removed"
    assert released == [dev.task]
    event = AuditEvent.objects.get(event_type=EventType.MEMBERSHIP_LEFT)
    assert event.actor == dev.user
    assert event.changes == {"released_task_ids": [dev.task.pk]}
    release_event = AuditEvent.objects.get(event_type=EventType.TASK_STATUS_CHANGED)
    assert release_event.changes["comment"] == "Released: member left"


def test_leave_project_emails_admins_with_verified_email(
    project, dev, make_user, add_member, mailoutbox, django_capture_on_commit_callbacks
):
    now = timezone.now()
    project.owner.email, project.owner.email_verified_at = "owner@example.com", now
    project.owner.save()
    verified = add_member(project, make_user("v", email="v@example.com"), Role.PROJECT_ADMIN)
    verified.user.email_verified_at = now
    verified.user.save()
    add_member(project, make_user("u", email="u@example.com"), Role.PROJECT_ADMIN)  # unverified
    add_member(project, make_user("m", email="m@example.com", email_verified_at=now), Role.MANAGER)

    with django_capture_on_commit_callbacks(execute=True):
        services.leave_project(actor=dev.user, project=project)

    assert sorted(to for mail in mailoutbox for to in mail.to) == [
        "owner@example.com",
        "v@example.com",
    ]
    assert project.name in mailoutbox[0].body
    # The developer has no name, so the mail uses the member name from the project pages.
    assert mailoutbox[0].subject == f"Member 2 left {project.name}"
    assert mailoutbox[0].body.startswith("Member 2 left")


def test_owner_cannot_leave(project):
    with pytest.raises(ValidationError):
        services.leave_project(actor=project.owner, project=project)


def test_non_member_cannot_leave(project, make_user):
    with pytest.raises(PermissionDenied):
        services.leave_project(actor=make_user("stranger"), project=project)


def test_leave_rejected_in_closed_project(project, dev):
    close(project)

    with pytest.raises(ValidationError):
        services.leave_project(actor=dev.user, project=project)


# --- revoke_role with release ---


def test_revoke_role_releases_tasks_that_needed_it(project, dev):
    services.revoke_role(actor=project.owner, membership=dev, role=Role.DEVELOPER)

    dev.task.refresh_from_db()
    assert (dev.task.status, dev.task.assignee) == (Status.TODO, None)
    event = AuditEvent.objects.get(event_type=EventType.ROLE_REVOKED)
    assert event.changes == {"role": "developer", "released_task_ids": [dev.task.pk]}
    release_event = AuditEvent.objects.get(event_type=EventType.TASK_STATUS_CHANGED)
    assert release_event.changes["comment"] == "Released: role revoked"


def test_revoke_other_role_keeps_tasks(project, dev):
    dev.roles.create(role=Role.TESTER)

    services.revoke_role(actor=project.owner, membership=dev, role=Role.TESTER)

    dev.task.refresh_from_db()
    assert dev.task.assignee == dev.user


# --- close_project / reopen_project ---


def test_owner_closes_and_reopens_project(project):
    services.close_project(actor=project.owner, project=project)
    project.refresh_from_db()
    assert project.is_closed

    services.reopen_project(actor=project.owner, project=project)
    project.refresh_from_db()
    assert not project.is_closed
    assert [e.event_type for e in AuditEvent.objects.order_by("pk")][-2:] == [
        EventType.PROJECT_CLOSED,
        EventType.PROJECT_REOPENED,
    ]


def test_only_owner_closes_project(project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user

    with pytest.raises(PermissionDenied):
        services.close_project(actor=admin, project=project)


def test_close_rejects_closed_and_reopen_rejects_open(project):
    with pytest.raises(ValidationError):
        services.reopen_project(actor=project.owner, project=project)
    close(project)
    with pytest.raises(ValidationError):
        services.close_project(actor=project.owner, project=project)


def test_only_owner_reopens_project(project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user
    close(project)

    with pytest.raises(PermissionDenied):
        services.reopen_project(actor=admin, project=project)


# --- transfer_ownership ---


def test_transfer_ownership_to_another_admin(project, make_user, add_member):
    old_owner = project.owner
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user

    services.transfer_ownership(actor=old_owner, project=project, new_owner=admin)

    project.refresh_from_db()
    assert project.owner == admin
    event = AuditEvent.objects.get(event_type=EventType.PROJECT_OWNERSHIP_TRANSFERRED)
    assert event.affected_user == admin
    assert event.changes == {"from_user_id": old_owner.pk, "to_user_id": admin.pk}
    # The former owner keeps the roles and can now leave.
    services.leave_project(actor=old_owner, project=project)


def test_transfer_requires_active_project_admin(project, make_user, add_member):
    manager = add_member(project, make_user("manager"), Role.MANAGER).user

    with pytest.raises(ValidationError):
        services.transfer_ownership(actor=project.owner, project=project, new_owner=manager)
    with pytest.raises(ValidationError):
        services.transfer_ownership(actor=project.owner, project=project, new_owner=project.owner)


def test_only_owner_transfers_ownership(project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user

    with pytest.raises(PermissionDenied):
        services.transfer_ownership(actor=admin, project=project, new_owner=admin)


def test_transfer_rejected_in_closed_project(project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user
    close(project)

    with pytest.raises(ValidationError):
        services.transfer_ownership(actor=project.owner, project=project, new_owner=admin)
