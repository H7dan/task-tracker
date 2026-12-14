"""Status transitions, assignment operations, and pool claiming (step 1.6)."""

from types import SimpleNamespace

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from audit.models import AuditEvent
from projects.access import has_role, member_permissions
from projects.models import MembershipRole
from tasks import services
from tasks.access import TRANSITIONS, available_transitions, can_transition, claim_permission
from tasks.models import Task

Role = MembershipRole.Role
Status = Task.Status
EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


@pytest.fixture
def team(make_project, make_user, add_member):
    """A project with one member per role; the owner holds the creator roles."""
    project = make_project()
    people = {"owner": project.owner, "project": project}
    for name, roles in {
        "creator": [Role.TASK_CREATOR],
        "manager": [Role.MANAGER],
        "dev": [Role.DEVELOPER],
        "dev2": [Role.DEVELOPER],
        "tester": [Role.TESTER],
        "tester2": [Role.TESTER],
        "admin": [Role.PROJECT_ADMIN],
        "observer": [Role.OBSERVER],
    }.items():
        people[name] = make_user(name)
        people[f"{name}_membership"] = add_member(project, people[name], *roles)
    return SimpleNamespace(**people)


@pytest.fixture
def task_in(team):
    """Factory: a task in a status with the given participants, written directly."""

    def make(status, assignee=None, developer=None, tester=None):
        return Task.objects.create(
            project=team.project,
            created_by=team.creator,
            status=status,
            assignee=assignee,
            developer=developer,
            tester=tester,
        )

    return make


def transition(task, actor, to_status, comment="Done", **kwargs):
    return services.transition_task_status(
        actor=actor, task=task, to_status=to_status, comment=comment, **kwargs
    )


def events(event_type):
    return list(AuditEvent.objects.filter(event_type=event_type).order_by("pk"))


def close(project):
    project.closed_at = timezone.now()
    project.save()


# --- access helpers ---


def test_has_role_requires_active_membership(team):
    assert has_role(team.dev, team.project, Role.DEVELOPER)
    assert not has_role(team.dev, team.project, Role.TESTER)

    team.dev_membership.status = "removed"
    team.dev_membership.removed_at = timezone.now()
    team.dev_membership.save()

    assert not has_role(team.dev, team.project, Role.DEVELOPER)


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (Status.DRAFT, "task.claim_draft"),
        (Status.TODO, "task.claim_development"),
        (Status.REWORK, "task.claim_development"),
        (Status.READY_FOR_TESTING, "task.claim_testing"),
        (Status.IN_PROGRESS, None),
        (Status.TESTING, None),
        (Status.PRODUCTION, None),
        (Status.CLOSED, None),
    ],
)
def test_claim_permission_by_pool(task_in, status, code):
    assert claim_permission(Task(status=status, assignee=None)) == code


def test_assigned_task_is_not_in_a_pool(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)

    assert claim_permission(task) is None


# Who may run each transition; "assignee" means the actor is the task's assignee.
ALLOWED = [
    (Status.DRAFT, Status.TODO, "creator", True),
    (Status.DRAFT, Status.TODO, "manager", True),
    (Status.TODO, Status.IN_PROGRESS, "dev", True),
    (Status.IN_PROGRESS, Status.READY_FOR_TESTING, "dev", True),
    (Status.IN_PROGRESS, Status.READY_FOR_TESTING, "manager", False),
    (Status.READY_FOR_TESTING, Status.TESTING, "tester", True),
    (Status.TESTING, Status.PRODUCTION, "tester", True),
    (Status.TESTING, Status.REWORK, "tester", True),
    (Status.REWORK, Status.IN_PROGRESS, "dev", True),
    (Status.PRODUCTION, Status.REWORK, "manager", False),
    (Status.PRODUCTION, Status.CLOSED, "manager", False),
    *[(status, Status.CLOSED, "manager", False) for status in sorted(Task.ACTIVE_STATUSES)],
    (Status.CLOSED, Status.DRAFT, "creator", False),
    (Status.CLOSED, Status.DRAFT, "manager", False),
]

# Allowed transitions refused to these actors, again with the assignee flag.
REFUSED = [
    (Status.DRAFT, Status.TODO, "creator", False),
    (Status.DRAFT, Status.TODO, "dev", True),
    (Status.TODO, Status.IN_PROGRESS, "dev", False),
    (Status.TODO, Status.IN_PROGRESS, "manager", False),
    (Status.IN_PROGRESS, Status.READY_FOR_TESTING, "dev", False),
    (Status.READY_FOR_TESTING, Status.TESTING, "tester", False),
    (Status.READY_FOR_TESTING, Status.TESTING, "manager", False),
    (Status.TESTING, Status.PRODUCTION, "manager", False),
    (Status.TESTING, Status.REWORK, "dev", True),
    (Status.PRODUCTION, Status.REWORK, "tester", False),
    (Status.PRODUCTION, Status.CLOSED, "creator", False),
    (Status.TODO, Status.CLOSED, "admin", False),
    (Status.CLOSED, Status.DRAFT, "dev", False),
    (Status.CLOSED, Status.DRAFT, "admin", False),
    (Status.DRAFT, Status.CLOSED, "observer", False),
]


def fake_task(team, status, actor_name, is_assignee):
    actor = getattr(team, actor_name)
    other = team.owner
    return actor, Task(
        project=team.project, status=status, assignee=actor if is_assignee else other
    )


@pytest.mark.parametrize(("from_status", "to_status", "actor_name", "is_assignee"), ALLOWED)
def test_can_transition_allows(team, from_status, to_status, actor_name, is_assignee):
    actor, task = fake_task(team, from_status, actor_name, is_assignee)

    assert can_transition(actor, task, to_status, member_permissions(actor, team.project))


@pytest.mark.parametrize(("from_status", "to_status", "actor_name", "is_assignee"), REFUSED)
def test_can_transition_refuses(team, from_status, to_status, actor_name, is_assignee):
    actor, task = fake_task(team, from_status, actor_name, is_assignee)

    assert not can_transition(actor, task, to_status, member_permissions(actor, team.project))


def test_transition_table_has_no_other_pairs():
    allowed = {(f, t) for f, t, _, _ in ALLOWED}

    assert set(TRANSITIONS) == allowed


def test_available_transitions_for_assigned_developer(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)
    permissions = member_permissions(team.dev, team.project)

    assert available_transitions(team.dev, task, permissions) == [Status.IN_PROGRESS]


# --- transition_task_status: checks ---


def test_transition_outside_the_table_is_rejected(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)

    with pytest.raises(ValidationError):
        transition(task, team.dev, Status.PRODUCTION)


def test_transition_without_permission_is_denied(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)

    with pytest.raises(PermissionDenied):
        transition(task, team.dev2, Status.IN_PROGRESS)


def test_non_member_is_denied(team, task_in, make_user):
    task = task_in(Status.TODO, team.dev, team.dev)

    with pytest.raises(PermissionDenied):
        transition(task, make_user("stranger"), Status.IN_PROGRESS)


@pytest.mark.parametrize("comment", ["", "   \n"])
def test_transition_requires_comment(team, task_in, comment):
    task = task_in(Status.TODO, team.dev, team.dev)

    with pytest.raises(ValidationError):
        transition(task, team.dev, Status.IN_PROGRESS, comment=comment)
    task.refresh_from_db()
    assert task.status == Status.TODO


def test_transition_rejected_in_closed_project(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)
    close(team.project)

    with pytest.raises(ValidationError):
        transition(task, team.dev, Status.IN_PROGRESS)


def test_transition_rejected_when_assignee_is_not_active(team, task_in):
    task = task_in(Status.IN_PROGRESS, team.dev, team.dev)
    team.dev_membership.status = "removed"
    team.dev_membership.removed_at = timezone.now()
    team.dev_membership.save()

    with pytest.raises(ValidationError):
        transition(task, team.manager, Status.CLOSED)


def test_transition_rolls_back_when_audit_fails(team, task_in, monkeypatch):
    task = task_in(Status.TODO, team.dev, team.dev)

    def broken(*args, **kwargs):
        raise RuntimeError("audit is down")

    monkeypatch.setattr(services, "record_event", broken)

    with pytest.raises(RuntimeError):
        transition(task, team.dev, Status.IN_PROGRESS)
    task.refresh_from_db()
    assert task.status == Status.TODO


# --- transition_task_status: participants and audit ---


def test_status_change_is_audited_with_stripped_comment(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)
    assigned_at = task.assigned_at

    transition(task, team.dev, Status.IN_PROGRESS, comment="  Work started  ")

    task.refresh_from_db()
    assert (task.status, task.assignee) == (Status.IN_PROGRESS, team.dev)
    assert task.assigned_at == assigned_at
    [event] = events(EventType.TASK_STATUS_CHANGED)
    assert event.task == task and event.actor == team.dev
    assert event.changes == {
        "from_status": "todo",
        "to_status": "in_progress",
        "comment": "Work started",
    }
    assert events(EventType.TASK_ASSIGNED) == []


def test_finalize_assigns_developer_and_advance_tester(team, task_in):
    task = task_in(Status.DRAFT, team.creator)

    transition(task, team.creator, Status.TODO, developer=team.dev, tester=team.tester)

    task.refresh_from_db()
    assert (task.status, task.assignee, task.developer, task.tester) == (
        Status.TODO,
        team.dev,
        team.dev,
        team.tester,
    )
    [event] = events(EventType.TASK_ASSIGNED)
    assert event.affected_user == team.dev
    assert event.changes == {
        "reason": "assign",
        "from_user_id": team.creator.pk,
        "to_user_id": team.dev.pk,
    }


def test_finalize_without_developer_uses_development_pool(team, task_in):
    task = task_in(Status.DRAFT, team.creator)

    transition(task, team.creator, Status.TODO)

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (None, None, None)
    [event] = events(EventType.TASK_ASSIGNED)
    assert event.affected_user == team.creator
    assert event.changes["reason"] == "pool"


@pytest.mark.parametrize(
    ("developer", "tester"), [("tester", None), ("observer", None), (None, "dev")]
)
def test_finalize_requires_matching_roles(team, task_in, developer, tester):
    task = task_in(Status.DRAFT, team.creator)

    with pytest.raises(ValidationError):
        transition(
            task,
            team.creator,
            Status.TODO,
            developer=developer and getattr(team, developer),
            tester=tester and getattr(team, tester),
        )


def test_submit_goes_to_selected_tester(team, task_in):
    task = task_in(Status.IN_PROGRESS, team.dev, team.dev, team.tester)

    transition(task, team.dev, Status.READY_FOR_TESTING)

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (team.tester, team.dev, team.tester)
    assert events(EventType.TASK_ASSIGNED)[0].changes["reason"] == "assign"


def test_submit_without_tester_goes_to_testing_pool(team, task_in):
    task = task_in(Status.IN_PROGRESS, team.dev, team.dev)

    transition(task, team.dev, Status.READY_FOR_TESTING)

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (None, team.dev, None)
    assert events(EventType.TASK_ASSIGNED)[0].changes["reason"] == "pool"


def test_submit_goes_to_pool_when_tester_lost_the_role(team, task_in):
    task = task_in(Status.IN_PROGRESS, team.dev, team.dev, team.tester)
    team.tester_membership.roles.all().delete()

    transition(task, team.dev, Status.READY_FOR_TESTING)

    task.refresh_from_db()
    assert (task.assignee, task.tester) == (None, None)


def test_manager_may_choose_the_testing_pool(team, task_in):
    task = task_in(Status.IN_PROGRESS, team.dev, team.dev, team.tester)

    transition(task, team.manager, Status.READY_FOR_TESTING, to_testing_pool=True)

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (None, team.dev, None)


def test_testing_pool_choice_is_ignored_for_developer(team, task_in):
    task = task_in(Status.IN_PROGRESS, team.dev, team.dev, team.tester)

    transition(task, team.dev, Status.READY_FOR_TESTING, to_testing_pool=True)

    task.refresh_from_db()
    assert task.assignee == team.tester


@pytest.mark.parametrize("from_status", [Status.TESTING, Status.PRODUCTION])
def test_rework_returns_to_developer_and_keeps_tester(team, task_in, from_status):
    on_tester = from_status == Status.TESTING
    task = task_in(from_status, team.tester if on_tester else None, team.dev, team.tester)
    actor = team.tester if on_tester else team.manager

    transition(task, actor, Status.REWORK, comment="Login fails")

    task.refresh_from_db()
    assert (task.status, task.assignee, task.developer, task.tester) == (
        Status.REWORK,
        team.dev,
        team.dev,
        team.tester,
    )


def test_rework_goes_to_development_pool_when_developer_lost_the_role(team, task_in):
    task = task_in(Status.TESTING, team.tester, team.dev, team.tester)
    team.dev_membership.roles.all().delete()

    transition(task, team.tester, Status.REWORK, comment="Login fails")

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (None, None, team.tester)


def test_production_clears_assignee_and_keeps_record(team, task_in):
    task = task_in(Status.TESTING, team.tester, team.dev, team.tester)

    transition(task, team.tester, Status.PRODUCTION)

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (None, team.dev, team.tester)
    assert events(EventType.TASK_ASSIGNED) == []


def test_manager_cancels_task_in_progress(team, task_in):
    task = task_in(Status.IN_PROGRESS, team.dev, team.dev)

    transition(task, team.manager, Status.CLOSED, comment="Task cancelled")

    task.refresh_from_db()
    assert (task.status, task.assignee, task.developer) == (Status.CLOSED, None, team.dev)


def test_reopen_closed_makes_actor_draft_owner(team, task_in):
    task = task_in(Status.CLOSED, None, team.dev, team.tester)

    transition(task, team.creator, Status.DRAFT, comment="Needs more work")

    task.refresh_from_db()
    assert (task.status, task.assignee, task.developer, task.tester) == (
        Status.DRAFT,
        team.creator,
        None,
        None,
    )
    assert events(EventType.TASK_ASSIGNED)[0].changes["reason"] == "assign"


def test_full_cycle_from_draft_to_closure(team):
    task = services.create_task(actor=team.creator, project=team.project)

    transition(task, team.creator, Status.TODO, tester=team.tester)
    services.claim_task(actor=team.dev, task=task)
    for actor, to_status in [
        (team.dev, Status.IN_PROGRESS),
        (team.dev, Status.READY_FOR_TESTING),
        (team.tester, Status.TESTING),
        (team.tester, Status.REWORK),
        (team.dev, Status.IN_PROGRESS),
        (team.dev, Status.READY_FOR_TESTING),
        (team.tester, Status.TESTING),
        (team.tester, Status.PRODUCTION),
        (team.manager, Status.CLOSED),
    ]:
        transition(task, actor, to_status)

    task.refresh_from_db()
    assert (task.status, task.developer, task.tester) == (Status.CLOSED, team.dev, team.tester)
    assert len(events(EventType.TASK_STATUS_CHANGED)) == 10


# --- claim_task: development and testing pools ---


@pytest.mark.parametrize("status", [Status.TODO, Status.REWORK])
def test_developer_claims_from_development_pool(team, task_in, status):
    task = task_in(status, tester=team.tester)

    services.claim_task(actor=team.dev, task=task)

    task.refresh_from_db()
    assert (task.status, task.assignee, task.developer, task.tester) == (
        status,
        team.dev,
        team.dev,
        team.tester,
    )
    assert events(EventType.TASK_ASSIGNED)[0].changes["reason"] == "claim"


def test_tester_claims_from_testing_pool(team, task_in):
    task = task_in(Status.READY_FOR_TESTING, developer=team.dev)

    services.claim_task(actor=team.tester, task=task)

    task.refresh_from_db()
    assert (task.status, task.assignee, task.tester) == (
        Status.READY_FOR_TESTING,
        team.tester,
        team.tester,
    )


@pytest.mark.parametrize(
    ("status", "actor_name"),
    [
        (Status.TODO, "tester"),
        (Status.TODO, "manager"),
        (Status.READY_FOR_TESTING, "dev"),
        (Status.READY_FOR_TESTING, "admin"),
    ],
)
def test_pool_claim_requires_matching_role(team, task_in, status, actor_name):
    task = task_in(status, developer=team.dev if status == Status.READY_FOR_TESTING else None)

    with pytest.raises(PermissionDenied):
        services.claim_task(actor=getattr(team, actor_name), task=task)


# --- set_assignee ---


@pytest.mark.parametrize("status", [Status.TODO, Status.REWORK, Status.IN_PROGRESS])
def test_manager_replaces_developer(team, task_in, status):
    task = task_in(status, team.dev, team.dev, team.tester)

    services.set_assignee(actor=team.manager, task=task, user=team.dev2)

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (team.dev2, team.dev2, team.tester)
    [event] = events(EventType.TASK_ASSIGNED)
    assert event.affected_user == team.dev2
    assert event.changes == {
        "reason": "assign",
        "from_user_id": team.dev.pk,
        "to_user_id": team.dev2.pk,
    }


@pytest.mark.parametrize("status", [Status.READY_FOR_TESTING, Status.TESTING])
def test_manager_replaces_tester(team, task_in, status):
    task = task_in(status, team.tester, team.dev, team.tester)

    services.set_assignee(actor=team.manager, task=task, user=team.tester2)

    task.refresh_from_db()
    assert (task.assignee, task.developer, task.tester) == (team.tester2, team.dev, team.tester2)


@pytest.mark.parametrize(
    ("status", "cleared"),
    [
        (Status.TODO, "developer"),
        (Status.REWORK, "developer"),
        (Status.READY_FOR_TESTING, "tester"),
    ],
)
def test_manager_sends_task_to_pool(team, task_in, status, cleared):
    on_tester = status == Status.READY_FOR_TESTING
    task = task_in(status, team.tester if on_tester else team.dev, team.dev, team.tester)
    assigned_at = task.assigned_at

    services.set_assignee(actor=team.manager, task=task, user=None)

    task.refresh_from_db()
    assert task.assignee is None and getattr(task, cleared) is None
    assert task.assigned_at > assigned_at
    [event] = events(EventType.TASK_ASSIGNED)
    assert event.changes["reason"] == "pool"
    assert event.affected_user == (team.tester if on_tester else team.dev)


@pytest.mark.parametrize("status", [Status.IN_PROGRESS, Status.TESTING])
def test_task_in_work_cannot_go_to_pool(team, task_in, status):
    user = team.tester if status == Status.TESTING else team.dev
    task = task_in(status, user, team.dev, team.tester)

    with pytest.raises(ValidationError):
        services.set_assignee(actor=team.manager, task=task, user=None)


@pytest.mark.parametrize("status", [Status.DRAFT, Status.PRODUCTION, Status.CLOSED])
def test_set_assignee_rejected_outside_unfinished_phases(team, task_in, status):
    task = task_in(status, team.creator if status == Status.DRAFT else None)

    with pytest.raises(ValidationError):
        services.set_assignee(actor=team.manager, task=task, user=team.dev)


@pytest.mark.parametrize(
    ("status", "user_name"), [(Status.TODO, "tester"), (Status.TESTING, "dev")]
)
def test_set_assignee_requires_phase_role(team, task_in, status, user_name):
    on_tester = status == Status.TESTING
    task = task_in(status, team.tester if on_tester else team.dev, team.dev, team.tester)

    with pytest.raises(ValidationError):
        services.set_assignee(actor=team.manager, task=task, user=getattr(team, user_name))


@pytest.mark.parametrize("actor_name", ["creator", "dev", "admin"])
def test_set_assignee_requires_task_assign(team, task_in, actor_name):
    task = task_in(Status.TODO, team.dev, team.dev)

    with pytest.raises(PermissionDenied):
        services.set_assignee(actor=getattr(team, actor_name), task=task, user=team.dev2)


def test_set_assignee_to_same_user_changes_nothing(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)
    assigned_at = task.assigned_at

    services.set_assignee(actor=team.manager, task=task, user=team.dev)

    task.refresh_from_db()
    assert task.assigned_at == assigned_at
    assert events(EventType.TASK_ASSIGNED) == []


# --- set_tester ---


@pytest.mark.parametrize("status", [Status.TODO, Status.IN_PROGRESS, Status.REWORK])
def test_manager_selects_advance_tester(team, task_in, status):
    task = task_in(status, team.dev, team.dev)

    services.set_tester(actor=team.manager, task=task, tester=team.tester)

    task.refresh_from_db()
    assert (task.assignee, task.tester) == (team.dev, team.tester)
    [event] = events(EventType.TASK_ASSIGNED)
    assert event.affected_user == team.tester
    assert event.changes == {"reason": "tester", "from_user_id": None, "to_user_id": team.tester.pk}


def test_manager_clears_advance_tester(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev, team.tester)

    services.set_tester(actor=team.manager, task=task, tester=None)

    task.refresh_from_db()
    assert task.tester is None
    assert events(EventType.TASK_ASSIGNED)[0].affected_user == team.tester


def test_set_tester_requires_tester_role(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)

    with pytest.raises(ValidationError):
        services.set_tester(actor=team.manager, task=task, tester=team.dev2)


@pytest.mark.parametrize("status", [Status.READY_FOR_TESTING, Status.PRODUCTION])
def test_set_tester_rejected_outside_development(team, task_in, status):
    task = task_in(status, None, team.dev)

    with pytest.raises(ValidationError):
        services.set_tester(actor=team.manager, task=task, tester=team.tester)


def test_set_tester_requires_task_assign(team, task_in):
    task = task_in(Status.TODO, team.dev, team.dev)

    with pytest.raises(PermissionDenied):
        services.set_tester(actor=team.dev, task=task, tester=team.tester)
