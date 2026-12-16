"""Comment services. Each runs in one transaction: lock, check, change, record the event."""

import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.db import transaction

from audit.models import AuditEvent
from audit.services import record_event
from projects.access import ensure_project_writable, get_active_membership
from projects.models import Project
from tasks.services import lock_task

from .access import can_comment
from .models import Comment, CommentAttachment
from .uploads import MAX_FILES, storage_key, validate_upload

logger = logging.getLogger(__name__)


def add_comment(actor, task, body, files=()):
    """Add a comment with up to 5 files by an active member; records comment.created.

    Files are validated, then uploaded before the transaction, and deleted again when the
    write fails, so a rejected comment leaves no files (docs/low-level/phase-2/services.md).
    Raises PermissionDenied for a non-member, and ValidationError for a closed project,
    a Closed task, an invalid file, more than 5 files, an empty body without files, or
    a file that storage did not accept.
    """
    files = list(files)
    # Checks that need no database run first, so nothing is uploaded in vain.
    if len(files) > MAX_FILES:
        raise ValidationError(f"A comment can have at most {MAX_FILES} files.")
    if not body.strip() and not files:
        raise ValidationError("A comment cannot be empty or contain only spaces.")
    mime_types = [validate_upload(file) for file in files]

    keys = []
    try:
        for file in files:
            keys.append(_store(task, file))
        return _create_comment(actor, task, body, files, mime_types, keys)
    except Exception:
        delete_files(keys)
        raise


@transaction.atomic
def _create_comment(actor, task, body, files, mime_types, keys):
    # Lock order: the project, then the task. The project lock queues the comment with
    # project closing and member removal; the task lock, with a transition to Closed.
    project = Project.objects.select_for_update().get(pk=task.project_id)
    task = lock_task(task)
    task.project = project
    if get_active_membership(actor, project) is None:
        raise PermissionDenied
    ensure_project_writable(project)
    if not can_comment(task):
        raise ValidationError("A closed task is read-only until it is reopened.")

    comment = Comment.objects.create(task=task, author=actor, body=body)
    CommentAttachment.objects.bulk_create(
        CommentAttachment(
            comment=comment,
            storage_key=key,
            original_filename=file.name,
            mime_type=mime_type,
            size=file.size,
        )
        for file, mime_type, key in zip(files, mime_types, keys, strict=True)
    )
    record_event(
        AuditEvent.EventType.COMMENT_CREATED,
        project=project,
        actor=actor,
        target=comment,
        task=task,
        # File names only: the body may hold details that do not belong in the log.
        changes={"attachments": [file.name for file in files]},
    )
    return comment


def _store(task, file):
    """Upload a file under a new key; a storage failure becomes an error the form can show."""
    try:
        return default_storage.save(storage_key(task), file)
    except Exception as error:
        # boto3 raises many error classes; any of them means the file is not stored.
        # Logged, because the user sees only a request to try again.
        logger.exception("Could not store file %s", file.name)
        raise ValidationError("The files could not be saved. Please try again.") from error


def delete_files(keys):
    """Delete stored files; a failure is logged and never hides the original error."""
    for key in keys:
        try:
            default_storage.delete(key)
        except Exception:
            logger.exception("Could not delete stored file %s", key)
