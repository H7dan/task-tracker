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
