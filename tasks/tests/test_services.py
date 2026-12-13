from datetime import date

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from audit.models import AuditEvent
from projects.models import MembershipRole
from tasks import services
from tasks.models import Task

Role = MembershipRole.Role
EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


@pytest.fixture
def project(make_project):
    return make_project()


def member(project, make_user, add_member, name, *roles):
    user = make_user(name)
    add_member(project, user, *roles)
    return user


def to_draft_pool(task):
    Task.objects.filter(pk=task.pk).update(assignee=None)
    task.refresh_from_db()
    return task


def close(project):
    project.closed_at = timezone.now()
    project.save()


# --- create_task ---


def test_create_task_makes_draft_assigned_to_creator(project):
    task = services.create_task(actor=project.owner, project=project)

    assert task.status == Task.Status.DRAFT
    assert task.priority == Task.Priority.MEDIUM
    assert task.created_by == project.owner
    assert task.assignee == project.owner
    assert task.developer is None and task.tester is None


def test_create_task_records_event_with_task(project):
    task = services.create_task(actor=project.owner, project=project)

    event = AuditEvent.objects.get(event_type=EventType.TASK_CREATED)
    assert event.task == task
    assert event.target_type == "tasks.task"
    assert event.target_id == task.pk
    assert event.actor == project.owner


@pytest.mark.parametrize("roles", [(Role.MANAGER,), (Role.PROJECT_ADMIN, Role.DEVELOPER)])
def test_create_task_requires_task_create(project, make_user, add_member, roles):
    bob = member(project, make_user, add_member, "bob", *roles)

    with pytest.raises(PermissionDenied):
        services.create_task(actor=bob, project=project)


def test_create_task_rejects_non_member(project, make_user):
    with pytest.raises(PermissionDenied):
        services.create_task(actor=make_user("stranger"), project=project)


def test_create_task_rejects_closed_project(project):
    close(project)

    with pytest.raises(ValidationError):
        services.create_task(actor=project.owner, project=project)


def test_create_task_rolls_back_when_audit_fails(project, monkeypatch):
    def broken_record_event(*args, **kwargs):
        raise RuntimeError("audit failed")

    monkeypatch.setattr(services, "record_event", broken_record_event)

    with pytest.raises(RuntimeError):
        services.create_task(actor=project.owner, project=project)

    assert not Task.objects.exists()


# --- update_task ---


def test_update_task_saves_fields_and_records_only_changes(project):
    task = services.create_task(actor=project.owner, project=project)

    services.update_task(
        actor=project.owner,
        task=task,
        title="Fix login",
        description="",
        priority=Task.Priority.HIGH,
        due_date=date(2027, 1, 31),
    )

    task.refresh_from_db()
    assert task.title == "Fix login"
    assert task.priority == Task.Priority.HIGH
    event = AuditEvent.objects.get(event_type=EventType.TASK_UPDATED)
    assert event.task == task
    assert event.changes == {
        "title": {"old": "", "new": "Fix login"},
        "priority": {"old": "medium", "new": "high"},
        "due_date": {"old": None, "new": "2027-01-31"},
    }


def test_update_task_without_changes_records_nothing(project):
    task = services.create_task(actor=project.owner, project=project)

    services.update_task(actor=project.owner, task=task, title="", priority="medium")

    assert not AuditEvent.objects.filter(event_type=EventType.TASK_UPDATED).exists()


def test_manager_edits_any_task(project, make_user, add_member):
    task = services.create_task(actor=project.owner, project=project)
    manager = member(project, make_user, add_member, "bob", Role.MANAGER)

    services.update_task(actor=manager, task=task, title="By manager")

    task.refresh_from_db()
    assert task.title == "By manager"


def test_creator_edits_own_task_after_finalization(project, make_user, add_member):
    creator = member(project, make_user, add_member, "bob", Role.TASK_CREATOR)
    task = services.create_task(actor=creator, project=project)
    # Finalized into the development pool; transitions arrive in step 1.6.
    Task.objects.filter(pk=task.pk).update(status=Task.Status.TODO, assignee=None)

    services.update_task(actor=creator, task=task, title="Still mine")

    task.refresh_from_db()
    assert task.title == "Still mine"


def test_task_creator_edits_draft_assigned_to_them(project, make_user, add_member):
    task = to_draft_pool(services.create_task(actor=project.owner, project=project))
    bob = member(project, make_user, add_member, "bob", Role.TASK_CREATOR)
    services.claim_task(actor=bob, task=task)

    services.update_task(actor=bob, task=task, title="Claimed draft")

    task.refresh_from_db()
    assert task.title == "Claimed draft"


def test_task_creator_cannot_edit_foreign_task(project, make_user, add_member):
    task = services.create_task(actor=project.owner, project=project)
    bob = member(project, make_user, add_member, "bob", Role.TASK_CREATOR)

    with pytest.raises(PermissionDenied):
        services.update_task(actor=bob, task=task, title="X")


def test_assignee_rule_applies_only_to_drafts(project, make_user, add_member):
    task = services.create_task(actor=project.owner, project=project)
    bob = member(project, make_user, add_member, "bob", Role.TASK_CREATOR, Role.DEVELOPER)
    Task.objects.filter(pk=task.pk).update(status=Task.Status.TODO, assignee=bob, developer=bob)

    with pytest.raises(PermissionDenied):
        services.update_task(actor=bob, task=task, title="X")


@pytest.mark.parametrize(
    "roles",
    [(Role.DEVELOPER,), (Role.TESTER,), (Role.PROJECT_ADMIN,), (Role.OBSERVER,)],
)
def test_roles_without_edit_permissions_cannot_edit(project, make_user, add_member, roles):
    task = services.create_task(actor=project.owner, project=project)
    bob = member(project, make_user, add_member, "bob", *roles)

    with pytest.raises(PermissionDenied):
        services.update_task(actor=bob, task=task, title="X")


def test_update_task_rejects_closed_task(project):
    task = services.create_task(actor=project.owner, project=project)
    Task.objects.filter(pk=task.pk).update(status=Task.Status.CLOSED, assignee=None)

    with pytest.raises(ValidationError):
        services.update_task(actor=project.owner, task=task, title="X")


def test_update_task_rejects_closed_project(project):
    task = services.create_task(actor=project.owner, project=project)
    close(project)

    with pytest.raises(ValidationError):
        services.update_task(actor=project.owner, task=task, title="X")


def test_update_task_rejects_unknown_priority(project):
    task = services.create_task(actor=project.owner, project=project)

    with pytest.raises(ValidationError):
        services.update_task(actor=project.owner, task=task, priority="urgent")


def test_update_task_rejects_fields_outside_the_form(project, make_user):
    task = services.create_task(actor=project.owner, project=project)

    with pytest.raises(TypeError):
        services.update_task(actor=project.owner, task=task, assignee=make_user("bob"))


# --- claim_task ---


@pytest.mark.parametrize("role", [Role.TASK_CREATOR, Role.MANAGER])
def test_claim_draft_from_pool(project, make_user, add_member, role):
    task = to_draft_pool(services.create_task(actor=project.owner, project=project))
    pooled_at = task.assigned_at
    bob = member(project, make_user, add_member, "bob", role)

    services.claim_task(actor=bob, task=task)

    task.refresh_from_db()
    assert task.assignee == bob
    assert task.status == Task.Status.DRAFT
    assert task.assigned_at > pooled_at
    event = AuditEvent.objects.get(event_type=EventType.TASK_ASSIGNED)
    assert event.task == task
    assert event.affected_user == bob
    assert event.changes == {"reason": "claim", "from_user_id": None, "to_user_id": bob.pk}


@pytest.mark.parametrize("roles", [(Role.DEVELOPER,), (Role.PROJECT_ADMIN,), ()])
def test_claim_draft_requires_claim_draft(project, make_user, add_member, roles):
    task = to_draft_pool(services.create_task(actor=project.owner, project=project))
    bob = member(project, make_user, add_member, "bob", *roles)

    with pytest.raises(PermissionDenied):
        services.claim_task(actor=bob, task=task)


def test_claim_rejects_assigned_draft(project, make_user, add_member):
    task = services.create_task(actor=project.owner, project=project)
    bob = member(project, make_user, add_member, "bob", Role.TASK_CREATOR)

    with pytest.raises(ValidationError):
        services.claim_task(actor=bob, task=task)


def test_claim_rejects_closed_project(project):
    task = to_draft_pool(services.create_task(actor=project.owner, project=project))
    close(project)

    with pytest.raises(ValidationError):
        services.claim_task(actor=project.owner, task=task)
