"""Comment querysets; callers load the task through tasks.selectors.project_tasks first."""

from django.db.models import Prefetch
from django.http import Http404

from tasks.selectors import project_tasks

from .models import Comment, CommentAttachment


def task_comments(task):
    """The task's comments with their authors and files, oldest first, in two queries."""
    return (
        Comment.objects.filter(task=task)
        .select_related("author")
        .prefetch_related(
            Prefetch("attachments", CommentAttachment.objects.select_related("removed_by"))
        )
    )


def project_attachment(user, project, kind, attachment_id):
    """A file of a task the user can see in this project, unless removed; otherwise 404.

    kind "task" gets its model in step 2.4.
    """
    if kind != CommentAttachment.kind:
        raise Http404
    try:
        return CommentAttachment.objects.get(
            pk=attachment_id,
            removed_at__isnull=True,
            comment__task__in=project_tasks(user, project),
        )
    except CommentAttachment.DoesNotExist:
        raise Http404 from None
