"""Comment services. Each runs in one transaction: lock, check, change, record the event."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from audit.models import AuditEvent
from audit.services import record_event
from projects.access import ensure_project_writable, get_active_membership
from projects.models import Project
from tasks.services import lock_task

from .access import can_comment
from .models import Comment


@transaction.atomic
def add_comment(actor, task, body):
    """Add a comment by an active member; records comment.created without the body.

    Lock order: the project, then the task. The project lock queues the comment with
    project closing and member removal; the task lock, with a transition to Closed.
    Raises PermissionDenied for a non-member, and ValidationError for a closed project,
    a Closed task, or an empty body.
    """
    project = Project.objects.select_for_update().get(pk=task.project_id)
    task = lock_task(task)
    task.project = project
    if get_active_membership(actor, project) is None:
        raise PermissionDenied
    ensure_project_writable(project)
    if not can_comment(task):
        raise ValidationError("A closed task is read-only until it is reopened.")
    if not body.strip():
        raise ValidationError("A comment cannot be empty or contain only spaces.")

    comment = Comment.objects.create(task=task, author=actor, body=body)
    record_event(
        AuditEvent.EventType.COMMENT_CREATED,
        project=project,
        actor=actor,
        target=comment,
        task=task,
        # File names only: the body may hold details that do not belong in the log.
        changes={"attachments": []},
    )
    return comment
