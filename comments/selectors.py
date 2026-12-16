"""Comment querysets; callers load the task through tasks.selectors.project_tasks first."""

from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404

from tasks.selectors import project_tasks

from .models import Comment, CommentAttachment, TaskAttachment


def task_comments(task):
    """The task's comments with their authors and files, oldest first, in two queries."""
    return (
        Comment.objects.filter(task=task)
        .select_related("author")
        .prefetch_related(
            Prefetch("attachments", CommentAttachment.objects.select_related("removed_by"))
        )
    )


def task_attachments(task):
    """The task's own files with their uploaders, in upload order."""
    return TaskAttachment.objects.filter(task=task).select_related("uploaded_by", "removed_by")


def project_attachment(user, project, kind, attachment_id, include_removed=False):
    """A file of a task the user can see in this project; otherwise 404.

    A removed file is a 404 too, unless include_removed: removal reports it as an error.
    """
    tasks = project_tasks(user, project)
    if kind == CommentAttachment.kind:
        attachments = CommentAttachment.objects.filter(comment__task__in=tasks)
    elif kind == TaskAttachment.kind:
        attachments = TaskAttachment.objects.filter(task__in=tasks)
    else:
        raise Http404
    if not include_removed:
        attachments = attachments.filter(removed_at__isnull=True)
    return get_object_or_404(attachments, pk=attachment_id)
