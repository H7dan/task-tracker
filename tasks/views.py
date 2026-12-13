from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from projects.access import member_permissions
from projects.selectors import member_projects

from . import services
from .access import can_edit_task, claim_permission
from .forms import TaskForm
from .models import Task
from .selectors import project_tasks

PAGE_SIZE = 50


def _get_project(request, project_id):
    # 404, not 403, for non-members: the project's existence is not revealed.
    return get_object_or_404(member_projects(request.user), pk=project_id)


def _get_task(request, project_id, task_id):
    project = _get_project(request, project_id)
    # Scoped to the project in the URL, so a task ID from another project is a 404.
    task = get_object_or_404(project_tasks(request.user, project), pk=task_id)
    return project, task


@login_required
def task_list(request, project_id):
    project = _get_project(request, project_id)
    tasks = project_tasks(request.user, project).select_related("assignee")
    permissions = member_permissions(request.user, project)
    context = {
        "project": project,
        "page": Paginator(tasks, PAGE_SIZE).get_page(request.GET.get("page")),
        "can_create": "task.create" in permissions and not project.is_closed,
    }
    return render(request, "tasks/task_list.html", context)


@login_required
@require_POST
def task_create(request, project_id):
    project = _get_project(request, project_id)
    try:
        task = services.create_task(actor=request.user, project=project)
    except ValidationError as e:
        messages.error(request, e.messages[0])
        return redirect("task_list", project.pk)
    return redirect("task_edit", project.pk, task.pk)


@login_required
def task_detail(request, project_id, task_id):
    project, task = _get_task(request, project_id, task_id)
    permissions = member_permissions(request.user, project)
    writable = not project.is_closed
    context = {
        "project": project,
        "task": task,
        "can_edit": writable
        and task.status != Task.Status.CLOSED
        and can_edit_task(request.user, task, permissions),
        "can_claim": writable and claim_permission(task) in permissions,
    }
    return render(request, "tasks/task_detail.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def task_edit(request, project_id, task_id):
    project, task = _get_task(request, project_id, task_id)
    if request.method == "GET":
        # The service checks POST; GET is checked here so the page is not shown at all.
        if not can_edit_task(request.user, task, member_permissions(request.user, project)):
            raise PermissionDenied
        form = TaskForm(
            initial={
                "title": task.title,
                "description": task.description,
                "priority": task.priority,
                "due_date": task.due_date,
            }
        )
    else:
        form = TaskForm(request.POST)
        if form.is_valid():
            try:
                services.update_task(actor=request.user, task=task, **form.cleaned_data)
            except ValidationError as e:
                form.add_error(None, e)
            else:
                messages.success(request, "Task saved.")
                return redirect("task_detail", project.pk, task.pk)
    return render(request, "accounts/form.html", {"form": form, "title": "Edit task"})


@login_required
@require_POST
def task_claim(request, project_id, task_id):
    project, task = _get_task(request, project_id, task_id)
    try:
        services.claim_task(actor=request.user, task=task)
    except ValidationError as e:
        messages.error(request, e.messages[0])
    else:
        messages.success(request, "The task is now assigned to you.")
    return redirect("task_detail", project.pk, task.pk)
