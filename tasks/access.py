"""Contextual task permission checks.

Services enforce them, and views use the same functions to hide unavailable actions,
so each rule is written once. Codes are combined by projects.access.member_permissions.
"""

from .models import Task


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
    # Step 1.6 adds the development and testing pools.
    if task.status == Task.Status.DRAFT and task.assignee_id is None:
        return "task.claim_draft"
    return None
