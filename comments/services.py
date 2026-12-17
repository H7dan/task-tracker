"""Comment services. Each runs in one transaction: lock, check, change, record the event."""

import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from audit.models import AuditEvent
from audit.services import record_event
from notifications.models import OutgoingEmail
from notifications.services import queue_email
from projects.access import ensure_project_writable, get_active_membership, member_permissions
from projects.selectors import member_label
from tasks.access import can_edit_task
from tasks.models import Task
from tasks.services import lock_task, task_url, update_task

from .access import can_comment
from .models import Comment, CommentAttachment, TaskAttachment, TaskSubscription
from .selectors import comment_recipients
from .uploads import MAX_FILES, storage_key, validate_upload

logger = logging.getLogger(__name__)

CLOSED_TASK = "A closed task is read-only until it is reopened."
DRAFT_ONLY = "Files are attached to a task only while it is a draft; attach them to a comment."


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
    return _store_then_write(
        task, files, lambda keys: _create_comment(actor, task, body, files, mime_types, keys)
    )


@transaction.atomic
def _create_comment(actor, task, body, files, mime_types, keys):
    task = _lock_for_member_write(actor, task)
    project = task.project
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
    # Writing a comment makes the author a follower (docs/requirements.md).
    TaskSubscription.objects.get_or_create(task=task, user=actor)
    _notify_comment(comment, len(files))
    return comment


def _notify_comment(comment, file_count):
    """Queue the comment email to every recipient; called in the comment's transaction."""
    task = comment.task
    context = {
        "author": member_label(task.project, comment.author),
        "task": task,
        "comment": comment.body,
        "file_count": file_count,
        "url": f"{task_url(task)}#comment-{comment.pk}",
    }
    subject = f"New comment on Task #{task.pk} — {task.project.name}"
    for user in comment_recipients(task, comment.author):
        queue_email(user, OutgoingEmail.Kind.COMMENT, subject, "comments/emails/comment", context)


@transaction.atomic
def follow_task(actor, task):
    """Follow the task's comments by email; following twice keeps one row. Not audited.

    Raises PermissionDenied for a non-member, and ValidationError for a closed project or
    a Closed task.
    """
    task = _lock_for_member_write(actor, task)
    subscription, _ = TaskSubscription.objects.get_or_create(task=task, user=actor)
    return subscription


@transaction.atomic
def unfollow_task(actor, task):
    """Stop following the task's comments; does nothing when the actor does not follow.

    Raises PermissionDenied for a non-member, and ValidationError for a closed project,
    a Closed task, or the task's assignee, who always receives comment emails.
    """
    task = _lock_for_member_write(actor, task)
    if task.assignee_id == actor.pk:
        raise ValidationError("The assignee always receives comment emails.")
    TaskSubscription.objects.filter(task=task, user=actor).delete()


def add_task_attachments(actor, task, files, **fields):
    """Attach 1 to 5 files to a draft by its editor; records attachment.added for each file.

    Task fields, if given, are saved by update_task in the same transaction, so the edit
    page never leaves files attached to an edit that was rejected.

    Follows the order of add_comment: validate, store, write, and delete the stored files
    when the write fails. Raises PermissionDenied when the actor cannot edit the task
    (tasks.access.can_edit_task), and ValidationError for a closed project, a task that is
    not a draft, an invalid file, no files or more than 5, or a file that storage did not
    accept.
    """
    files = list(files)
    if not 0 < len(files) <= MAX_FILES:
        raise ValidationError(f"Choose 1 to {MAX_FILES} files.")
    mime_types = [validate_upload(file) for file in files]
    return _store_then_write(
        task,
        files,
        lambda keys: _create_task_attachments(actor, task, files, mime_types, keys, fields),
    )


@transaction.atomic
def _create_task_attachments(actor, task, files, mime_types, keys, fields):
    task = lock_task(task)
    if not can_edit_task(actor, task, member_permissions(actor, task.project)):
        raise PermissionDenied
    ensure_project_writable(task.project)
    if task.status != Task.Status.DRAFT:
        raise ValidationError(DRAFT_ONLY)
    attachments = TaskAttachment.objects.bulk_create(
        TaskAttachment(
            task=task,
            uploaded_by=actor,
            storage_key=key,
            original_filename=file.name,
            mime_type=mime_type,
            size=file.size,
        )
        for file, mime_type, key in zip(files, mime_types, keys, strict=True)
    )
    for attachment in attachments:
        record_event(
            AuditEvent.EventType.ATTACHMENT_ADDED,
            project=task.project,
            actor=actor,
            target=attachment,
            task=task,
            changes=_file_changes(attachment),
        )
    if fields:
        update_task(actor=actor, task=task, **fields)
    return attachments


@transaction.atomic
def remove_attachment(actor, attachment):
    """Remove an attachment by a project administrator, or a draft's task attachment by
    the draft's editor; records attachment.removed.

    The row stays with removed_at and removed_by, except for a draft's task attachment:
    removing it is a correction, so its row is deleted and the page shows nothing. The
    file is deleted from storage after the commit, so a rollback cannot lose it, and
    a failed deletion is only logged.
    Raises PermissionDenied without either right, and ValidationError for a closed
    project, a Closed task, or a file that is already removed.
    """
    model = type(attachment)
    task = attachment.task if model is TaskAttachment else attachment.comment.task
    # Lock order: the project, the task (queues removal with a transition to Closed),
    # then the attachment (queues two removals of the same file).
    task = lock_task(task)
    project = task.project
    # None when another request has already removed the file from a draft.
    attachment = model.objects.select_for_update().filter(pk=attachment.pk).first()
    permissions = member_permissions(actor, project)
    draft_file = model is TaskAttachment and task.status == Task.Status.DRAFT
    draft_editor = draft_file and can_edit_task(actor, task, permissions)
    if "attachment.remove" not in permissions and not draft_editor:
        raise PermissionDenied
    ensure_project_writable(project)
    if not can_comment(task):
        raise ValidationError(CLOSED_TASK)
    if attachment is None or attachment.is_removed:
        raise ValidationError("This file has already been removed.")

    if not draft_file:
        attachment.removed_at = timezone.now()
        attachment.removed_by = actor
        attachment.save(update_fields=["removed_at", "removed_by"])
    changes = _file_changes(attachment)
    if model is CommentAttachment:
        changes["comment_id"] = attachment.comment_id
    record_event(
        AuditEvent.EventType.ATTACHMENT_REMOVED,
        project=project,
        actor=actor,
        target=attachment,
        task=task,
        affected_user=attachment.uploader,
        changes=changes,
    )
    key = attachment.storage_key
    if draft_file:
        # After the event, which needs the row's id; the event keeps the file details.
        attachment.delete()
    transaction.on_commit(lambda: delete_files([key]))


def _lock_for_member_write(actor, task):
    """Lock the project and the task, and check that the actor may comment on the task."""
    task = lock_task(task)
    project = task.project
    if get_active_membership(actor, project) is None:
        raise PermissionDenied
    ensure_project_writable(project)
    if not can_comment(task):
        raise ValidationError(CLOSED_TASK)
    return task


def _file_changes(attachment):
    """What the audit log keeps about a file; never its content."""
    return {
        "filename": attachment.original_filename,
        "size": attachment.size,
        "mime_type": attachment.mime_type,
    }


def _store_then_write(task, files, write):
    """Store the files, then call write(keys); delete the stored files if anything fails."""
    keys = []
    try:
        for file in files:
            keys.append(_store(task, file))
        return write(keys)
    except Exception:
        delete_files(keys)
        raise


def _store(task, file):
    """Upload a file under a new key; a storage failure becomes an error the form can show."""
    key = storage_key(task)
    try:
        return default_storage.save(key, file)
    except Exception as error:
        # boto3 raises many error classes; any of them means the file is not stored.
        # Logged, because the user sees only a request to try again. The key, not the
        # original name: users choose names, and they may carry personal data.
        logger.exception("Could not store file %s", key)
        raise ValidationError("The files could not be saved. Please try again.") from error


def delete_files(keys):
    """Delete stored files; a failure is logged and never hides the original error."""
    for key in keys:
        try:
            default_storage.delete(key)
        except Exception:
            logger.exception("Could not delete stored file %s", key)
