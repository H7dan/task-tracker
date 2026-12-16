"""Contextual comment checks, shared by services and the task page."""

from tasks.models import Task


def can_comment(task):
    """Whether comments and attachments can be added to the task.

    Membership is checked separately: every active member may comment.
    """
    return not task.project.is_closed and task.status != Task.Status.CLOSED


def can_remove_attachments(task, permissions):
    """Whether files of the task can be removed; permissions are the actor's codes.

    Whether a given file is already removed is checked separately.
    """
    return "attachment.remove" in permissions and can_comment(task)
