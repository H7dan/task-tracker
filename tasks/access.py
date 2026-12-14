"""Contextual task permission checks.

Services enforce them, and views use the same functions to hide unavailable actions,
so each rule is written once. Codes are combined by projects.access.member_permissions.
"""

from .models import Task

Status = Task.Status

# Allowed transitions: (from, to) -> {permission code: the actor must be the assignee}.
# Any one matching code is enough. Mirrors docs/low-level/phase-1/permissions.md.
TRANSITIONS = {
    (Status.DRAFT, Status.TODO): {"task.finalize_draft": True},
    (Status.TODO, Status.IN_PROGRESS): {"task.work_development": True},
    (Status.IN_PROGRESS, Status.READY_FOR_TESTING): {
        "task.work_development": True,
        "task.submit_for_testing": False,
    },
    (Status.READY_FOR_TESTING, Status.TESTING): {"task.work_testing": True},
    (Status.TESTING, Status.PRODUCTION): {"task.work_testing": True},
    (Status.TESTING, Status.REWORK): {"task.work_testing": True},
    (Status.REWORK, Status.IN_PROGRESS): {"task.work_development": True},
    (Status.PRODUCTION, Status.REWORK): {"task.reopen_production": False},
    (Status.PRODUCTION, Status.CLOSED): {"task.close": False},
    # Cancellation; sorted so the action buttons keep a stable order.
    **{(status, Status.CLOSED): {"task.close": False} for status in sorted(Task.ACTIVE_STATUSES)},
    (Status.CLOSED, Status.DRAFT): {"task.reopen_closed": False},
}

# Statuses where a manager can change the assignee, and where the pool is also allowed.
ASSIGN_STATUSES = Task.DEVELOPMENT_STATUSES | Task.TESTING_STATUSES
POOL_STATUSES = {Status.TODO, Status.REWORK, Status.READY_FOR_TESTING}
# The advance tester can be chosen until the task is submitted for testing.
TESTER_STATUSES = Task.DEVELOPMENT_STATUSES


def can_edit_task(user, task, permissions):
    """Whether the user may edit title, description, priority, and due date.

    The read-only state of Closed tasks and closed projects is checked separately.
    """
    if "task.edit_any" in permissions:
        return True
    is_own = task.created_by_id == user.pk or (
        task.status == Task.Status.DRAFT and task.assignee_id == user.pk
    )
    return "task.edit_own" in permissions and is_own


def claim_permission(task):
    """The code needed to claim the task, or None when it is not in a pool."""
    if task.assignee_id is not None:
        return None
    return {
        Status.DRAFT: "task.claim_draft",
        Status.TODO: "task.claim_development",
        Status.REWORK: "task.claim_development",
        Status.READY_FOR_TESTING: "task.claim_testing",
    }.get(task.status)


def can_transition(user, task, to_status, permissions):
    """Whether the user may move the task to to_status; False for a pair outside the table."""
    rule = TRANSITIONS.get((task.status, to_status), {})
    return any(
        code in permissions and (not assignee_only or task.assignee_id == user.pk)
        for code, assignee_only in rule.items()
    )


def available_transitions(user, task, permissions):
    """Target statuses the user may move the task to, in table order."""
    return [
        to_status
        for from_status, to_status in TRANSITIONS
        if from_status == task.status and can_transition(user, task, to_status, permissions)
    ]
