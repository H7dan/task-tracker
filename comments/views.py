from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from projects.selectors import member_projects
from tasks.selectors import project_tasks

from . import services
from .access import can_comment
from .forms import CommentForm


@login_required
@require_http_methods(["GET", "POST"])
def comment_create(request, project_id, task_id):
    """The comment form as a page: the task page posts here, errors are shown here."""
    # 404 for non-members and for a task of another project, as on the task pages.
    project = get_object_or_404(member_projects(request.user), pk=project_id)
    task = get_object_or_404(project_tasks(request.user, project), pk=task_id)
    form = CommentForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            comment = services.add_comment(
                actor=request.user, task=task, body=form.cleaned_data["body"]
            )
        except ValidationError as e:
            form.add_error(None, e)
            # The task or project may have been closed while the user was typing.
            task.refresh_from_db()
            project.refresh_from_db()
            task.project = project
        else:
            messages.success(request, "Comment added.")
            url = reverse("task_detail", args=[project.pk, task.pk])
            return redirect(f"{url}#comment-{comment.pk}")
    context = {"project": project, "task": task, "form": form, "can_comment": can_comment(task)}
    return render(request, "comments/comment_form.html", context)
