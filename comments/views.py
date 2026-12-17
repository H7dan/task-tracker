from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from config.errors import show_error
from projects.selectors import get_member_project
from tasks.selectors import get_member_task

from . import services
from .access import can_comment
from .forms import CommentForm
from .models import TaskAttachment
from .selectors import project_attachment
from .storage import attachment_url


@login_required
@require_http_methods(["GET", "POST"])
def comment_create(request, project_id, task_id):
    """The comment form as a page: the task page posts here, errors are shown here."""
    project, task = get_member_task(request.user, project_id, task_id)
    form = CommentForm(request.POST, request.FILES) if request.method == "POST" else CommentForm()
    if request.method == "POST" and form.is_valid():
        try:
            comment = services.add_comment(
                actor=request.user,
                task=task,
                body=form.cleaned_data["body"],
                files=form.cleaned_data["files"],
            )
        except ValidationError as e:
            show_error(request, e, form)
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


FOLLOWED = "You follow the comments of this task."
UNFOLLOWED = "You no longer follow the comments of this task."


@login_required
@require_POST
def task_follow(request, project_id, task_id):
    return _change_follow(request, project_id, task_id, services.follow_task, FOLLOWED)


@login_required
@require_POST
def task_unfollow(request, project_id, task_id):
    return _change_follow(request, project_id, task_id, services.unfollow_task, UNFOLLOWED)


def _change_follow(request, project_id, task_id, service, success):
    """Follow or unfollow, then return to the comments of the task page."""
    project, task = get_member_task(request.user, project_id, task_id)
    try:
        service(actor=request.user, task=task)
    except ValidationError as e:
        show_error(request, e)
    else:
        messages.success(request, success)
    url = reverse("task_detail", args=[project.pk, task.pk])
    return redirect(f"{url}#comments")


@login_required
@require_GET
def attachment_open(request, project_id, kind, attachment_id):
    """Redirect a member to a short-lived presigned URL; pages link here, never to storage."""
    # Reading a file is allowed in a closed project and on a Closed task.
    project = get_member_project(request.user, project_id)
    attachment = project_attachment(request.user, project, kind, attachment_id)
    return redirect(attachment_url(attachment))


@login_required
@require_POST
def attachment_remove(request, project_id, kind, attachment_id):
    """Remove a file from the task page and return to where the file was shown."""
    project = get_member_project(request.user, project_id)
    # A removed file is found too, so a second click gets a message instead of a 404.
    attachment = project_attachment(
        request.user, project, kind, attachment_id, include_removed=True
    )
    try:
        services.remove_attachment(actor=request.user, attachment=attachment)
    except ValidationError as e:
        show_error(request, e)
    else:
        messages.success(request, "File removed.")
    if isinstance(attachment, TaskAttachment):
        task_id, anchor = attachment.task_id, "files"
    else:
        task_id, anchor = attachment.comment.task_id, f"comment-{attachment.comment_id}"
    url = reverse("task_detail", args=[project.pk, task_id])
    return redirect(f"{url}#{anchor}")
