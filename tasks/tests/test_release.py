"""Task release when a member is removed, leaves, or loses a role (step 1.7)."""

import pytest

from audit.models import AuditEvent
from projects.models import MembershipRole
from tasks import services
from tasks.models import Task
from tasks.selectors import member_open_tasks, release_marker

Role = MembershipRole.Role
Status = Task.Status
EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


def keep_roles(membership, *roles):
    """Leave the membership only these roles, as the caller of the release does first."""
    membership.roles.exclude(role__in=roles).delete()


def release(team, membership, cause="removed"):
    return services.release_member_tasks(actor=team.admin, membership=membership, cause=cause)


def events(event_type):
    return list(AuditEvent.objects.filter(event_type=event_type).order_by("pk"))


@pytest.mark.parametrize(
    ("status", "participant", "released_status"),
    [
        (Status.DRAFT, "creator", Status.DRAFT),
        (Status.TODO, "dev", Status.TODO),
        (Status.REWORK, "dev", Status.REWORK),
        (Status.IN_PROGRESS, "dev", Status.TODO),
        (Status.READY_FOR_TESTING, "tester", Status.READY_FOR_TESTING),
        (Status.TESTING, "tester", Status.READY_FOR_TESTING),
    ],
)
def test_assigned_task_goes_to_its_pool(team, task_in, status, participant, released_status):
    user = getattr(team, participant)
    field = {"dev": "developer", "tester": "tester"}.get(participant)
    task = task_in(status, assignee=user, **({field: user} if field else {}))
    membership = getattr(team, f"{participant}_membership")
    keep_roles(membership)

    released = release(team, membership)

    task.refresh_from_db()
    assert released == [task]
    assert task.status == released_status
    assert task.assignee is None
    if field:
        assert getattr(task, field) is None


def test_developer_and_tester_fields_of_other_tasks_are_cleared(team, task_in):
    testing = task_in(Status.TESTING, assignee=team.tester, developer=team.dev, tester=team.tester)
    todo = task_in(Status.TODO, assignee=team.dev2, developer=team.dev2, tester=team.dev)
    team.dev_membership.roles.create(role=Role.TESTER)
    keep_roles(team.dev_membership)

    release(team, team.dev_membership)

    testing.refresh_from_db()
    todo.refresh_from_db()
    assert (testing.status, testing.assignee, testing.developer) == (
        Status.TESTING,
        team.tester,
        None,
    )
    assert (todo.assignee, todo.developer, todo.tester) == (team.dev2, team.dev2, None)


@pytest.mark.parametrize("status", [Status.PRODUCTION, Status.CLOSED])
def test_completed_tasks_are_unchanged(team, task_in, status):
    task = task_in(status, developer=team.dev, tester=team.tester)
    keep_roles(team.dev_membership)

    assert release(team, team.dev_membership) == []

    task.refresh_from_db()
    assert task.developer == team.dev


def test_task_stays_while_member_holds_the_required_role(team, task_in):
    draft = task_in(Status.DRAFT, assignee=team.owner)
    owner_membership = team.project.memberships.get(user=team.owner)
    keep_roles(owner_membership, Role.PROJECT_ADMIN, Role.MANAGER)  # lost task_creator only

    assert release(team, owner_membership, cause="role_revoked") == []

    draft.refresh_from_db()
    assert draft.assignee == team.owner


def test_release_keeps_roles_of_other_participants(team, task_in):
    # The developer loses only the tester role: development work stays theirs.
    team.dev_membership.roles.create(role=Role.TESTER)
    task = task_in(Status.IN_PROGRESS, assignee=team.dev, developer=team.dev, tester=team.dev)
    keep_roles(team.dev_membership, Role.DEVELOPER)

    release(team, team.dev_membership, cause="role_revoked")

    task.refresh_from_db()
    assert (task.status, task.assignee, task.tester) == (Status.IN_PROGRESS, team.dev, None)


def test_release_records_status_and_assignment_events(team, task_in):
    task = task_in(Status.IN_PROGRESS, assignee=team.dev, developer=team.dev)
    before = task.assigned_at
    keep_roles(team.dev_membership)

    release(team, team.dev_membership, cause="left")

    task.refresh_from_db()
    assert task.assigned_at > before
    [status_event] = events(EventType.TASK_STATUS_CHANGED)
    assert status_event.actor == team.admin
    assert status_event.changes == {
        "from_status": Status.IN_PROGRESS,
        "to_status": Status.TODO,
        "comment": "Released: member left",
    }
    [assigned] = events(EventType.TASK_ASSIGNED)
    assert assigned.affected_user == team.dev
    assert assigned.changes == {
        "reason": "release",
        "cause": "left",
        "from_user_id": team.dev.pk,
        "to_user_id": None,
    }


def test_cleared_field_is_recorded_with_its_name(team, task_in):
    task = task_in(Status.TODO, assignee=team.dev, developer=team.dev, tester=team.tester)
    keep_roles(team.tester_membership)

    release(team, team.tester_membership, cause="role_revoked")

    [assigned] = events(EventType.TASK_ASSIGNED)
    assert assigned.task == task
    assert assigned.changes["field"] == "tester"
    assert assigned.changes["from_user_id"] == team.tester.pk
    # No status change for a task that kept its assignee.
    assert events(EventType.TASK_STATUS_CHANGED) == []


def test_member_open_tasks_lists_active_tasks_with_any_participant_role(team, task_in):
    assigned = task_in(Status.DRAFT, assignee=team.dev2)
    developed = task_in(
        Status.TESTING, assignee=team.tester, developer=team.dev2, tester=team.tester
    )
    task_in(Status.CLOSED, developer=team.dev2)
    task_in(Status.DRAFT, assignee=team.creator)

    assert set(member_open_tasks(team.dev2_membership)) == {assigned, developed}


# --- release marker ---


def released_task(team, task_in):
    task = task_in(Status.TODO, assignee=team.dev, developer=team.dev)
    keep_roles(team.dev_membership)
    release(team, team.dev_membership)
    task.refresh_from_db()
    return task


def test_marker_names_previous_assignee_and_cause(team, task_in):
    task = released_task(team, task_in)

    assert release_marker(task) == {"user": team.dev, "cause": "member removed"}


def test_marker_disappears_when_the_task_is_claimed(team, task_in):
    task = released_task(team, task_in)

    task = services.claim_task(actor=team.dev2, task=task)

    assert release_marker(task) is None


def test_marker_survives_advance_tester_selection(team, task_in):
    task = released_task(team, task_in)

    task = services.set_tester(actor=team.manager, task=task, tester=team.tester)

    assert release_marker(task)["user"] == team.dev


def test_marker_is_hidden_on_a_cancelled_task(team, task_in):
    task = released_task(team, task_in)

    task = services.transition_task_status(
        actor=team.manager, task=task, to_status=Status.CLOSED, comment="Task cancelled"
    )

    assert release_marker(task) is None


def test_marker_ignores_a_cleared_field(team, task_in):
    task = task_in(Status.TODO, tester=team.tester)
    keep_roles(team.tester_membership)
    release(team, team.tester_membership)

    assert release_marker(task) is None


def test_no_marker_without_release(team, task_in):
    assert release_marker(task_in(Status.DRAFT)) is None
    assert release_marker(task_in(Status.DRAFT, assignee=team.creator)) is None


def test_release_rolls_back_with_the_caller(team, task_in, monkeypatch):
    task = task_in(Status.TODO, assignee=team.dev, developer=team.dev)
    keep_roles(team.dev_membership)
    monkeypatch.setattr(services, "record_event", lambda *a, **k: 1 / 0)

    with pytest.raises(ZeroDivisionError):
        release(team, team.dev_membership)

    task.refresh_from_db()
    assert task.assignee == team.dev
