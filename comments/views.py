from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from projects.selectors import member_projects
from tasks.selectors import project_tasks

from . import services
from .access import can_comment
from .forms import CommentForm, TaskAttachmentForm
from .models import TaskAttachment
from .selectors import project_attachment
from .storage import attachment_url


@login_required
@require_http_methods(["GET", "POST"])
def comment_create(request, project_id, task_id):
    """The comment form as a page: the task page posts here, errors are shown here."""
    # 404 for non-members and for a task of another project, as on the task pages.
    project = get_object_or_404(member_projects(request.user), pk=project_id)
    task = get_object_or_404(project_tasks(request.user, project), pk=task_id)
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


@login_required
@require_GET
def attachment_open(request, project_id, kind, attachment_id):
    """Redirect a member to a short-lived presigned URL; pages link here, never to storage."""
    # Reading a file is allowed in a closed project and on a Closed task.
    project = get_object_or_404(member_projects(request.user), pk=project_id)
    attachment = project_attachment(request.user, project, kind, attachment_id)
    return redirect(attachment_url(attachment))


@login_required
@require_POST
def task_attachments_add(request, project_id, task_id):
    """Upload task files from the task page; an error returns there as a message."""
    project = get_object_or_404(member_projects(request.user), pk=project_id)
    task = get_object_or_404(project_tasks(request.user, project), pk=task_id)
    form = TaskAttachmentForm(request.POST, request.FILES)
    errors = [error for field_errors in form.errors.values() for error in field_errors]
    if not errors:
        try:
            services.add_task_attachments(
                actor=request.user, task=task, files=form.cleaned_data["files"]
            )
        except ValidationError as e:
            errors = e.messages
    # The form has no typed text to keep, so the task page shows the errors.
    for error in errors:
        messages.error(request, error)
    if not errors:
        messages.success(request, "Files attached.")
    url = reverse("task_detail", args=[project.pk, task.pk])
    return redirect(f"{url}#attachments")


@login_required
@require_POST
def attachment_remove(request, project_id, kind, attachment_id):
    """Remove a file from the task page and return to where the file was shown."""
    project = get_object_or_404(member_projects(request.user), pk=project_id)
    # A removed file is found too, so a second click gets a message instead of a 404.
    attachment = project_attachment(
        request.user, project, kind, attachment_id, include_removed=True
    )
    try:
        services.remove_attachment(actor=request.user, attachment=attachment)
    except ValidationError as e:
        messages.error(request, e.messages[0])
    else:
        messages.success(request, "File removed.")
    if isinstance(attachment, TaskAttachment):
        task_id, anchor = attachment.task_id, "attachments"
    else:
        task_id, anchor = attachment.comment.task_id, f"comment-{attachment.comment_id}"
    url = reverse("task_detail", args=[project.pk, task_id])
    return redirect(f"{url}#{anchor}")
