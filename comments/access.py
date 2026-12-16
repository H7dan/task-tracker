"""Contextual comment checks, shared by services and the task page."""

from tasks.models import Task


def can_comment(task):
    """Whether comments (and, from step 2.3, attachments) can be added to the task.

    Membership is checked separately: every active member may comment.
    """
    return not task.project.is_closed and task.status != Task.Status.CLOSED
