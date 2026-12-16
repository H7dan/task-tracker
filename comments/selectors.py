"""Comment querysets; callers load the task through tasks.selectors.project_tasks first."""

from .models import Comment


def task_comments(task):
    """The task's comments with their authors, oldest first, in one query."""
    return Comment.objects.filter(task=task).select_related("author")
