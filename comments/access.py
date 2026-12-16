"""Contextual comment checks, shared by services and the task page."""

from tasks.access import can_edit_task
from tasks.models import Task


def can_comment(task):
    """Whether comments and their attachments can be added to the task.

    Membership is checked separately: every active member may comment.
    """
    return not task.project.is_closed and task.status != Task.Status.CLOSED


def can_remove_attachments(task, permissions):
    """Whether any file of the task can be removed: a project administrator's right;
    permissions are the actor's codes.

    Whether a given file is already removed is checked separately.
    """
    return "attachment.remove" in permissions and can_comment(task)


def can_change_task_files(user, task, permissions):
    """Whether the user may attach files to the task and remove its task attachments.

    Task files belong to the draft, so its editors manage them until finalization;
    later files go into comments (docs/roles-and-workflow.md#task-fields).
    """
    return (
        not task.project.is_closed
        and task.status == Task.Status.DRAFT
        and can_edit_task(user, task, permissions)
    )
