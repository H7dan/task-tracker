from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from audit.models import AuditEvent
from comments.access import can_change_task_files, can_comment, can_remove_attachments
from comments.forms import CommentForm, TaskAttachmentForm
from comments.selectors import task_attachments, task_comments
from comments.services import add_task_attachments
from config.errors import show_error
from projects.access import member_permissions, require_permission
from projects.selectors import member_directory, member_projects

from . import services
from .access import (
    ASSIGN_STATUSES,
    TESTER_STATUSES,
    TRANSITIONS,
    available_transitions,
    can_edit_task,
    can_transition,
    claim_permission,
)
from .forms import AssignForm, TaskForm, TesterForm, TransitionForm, default_comment
from .models import Task
from .selectors import (
    DEFAULT_FILTER,
    DEFAULT_SORT,
    FILTERS,
    SORTS,
    filter_tasks,
    project_tasks,
    release_marker,
    sort_tasks,
    with_release_marker,
)

PAGE_SIZE = 50

# Task list columns: sort key and header label.
COLUMNS = [
    ("title", "Task"),
    ("status", "Status"),
    ("priority", "Priority"),
    ("assignee", "Assignee"),
    ("due_date", "Due date"),
    ("since", "Since"),
]


def _get_project(request, project_id):
    # 404, not 403, for non-members: the project's existence is not revealed.
    return get_object_or_404(member_projects(request.user), pk=project_id)


def _get_task(request, project_id, task_id):
    project = _get_project(request, project_id)
    # Scoped to the project in the URL, so a task ID from another project is a 404.
    task = get_object_or_404(project_tasks(request.user, project), pk=task_id)
    return project, task


def _sort_headers(sort):
    """Column headers: a click sorts by the column, a second click reverses the order."""
    headers = []
    for key, label in COLUMNS:
        arrow = {key: "▲", f"-{key}": "▼"}.get(sort, "")
        headers.append({"label": label, "sort": f"-{key}" if sort == key else key, "arrow": arrow})
    return headers


@login_required
def task_list(request, project_id):
    project = _get_project(request, project_id)
    # Unknown values fall back to the defaults: the URL may come from an old bookmark.
    current_filter = request.GET.get("filter")
    if current_filter not in FILTERS:
        current_filter = DEFAULT_FILTER
    sort = request.GET.get("sort", "")
    if sort.removeprefix("-") not in SORTS:
        sort = DEFAULT_SORT
    tasks = filter_tasks(
        project_tasks(request.user, project).select_related("assignee"),
        request.user,
        current_filter,
    )
    tasks = sort_tasks(tasks, sort)
    is_pool = current_filter.endswith("_pool")
    if is_pool:
        tasks = with_release_marker(tasks)
    page = Paginator(tasks, PAGE_SIZE).get_page(request.GET.get("page"))
    if is_pool:
        for task in page:
            task.release = release_marker(task)  # read from the prefetched event, no query
    permissions = member_permissions(request.user, project)
    context = {
        "project": project,
        "page": page,
        "filter": current_filter,
        "filters": FILTERS,
        "sort": sort,
        # Page links name both, or task-filter.js would open the filter saved in another tab.
        "query": {"filter": current_filter, "sort": sort},
        "headers": _sort_headers(sort),
        "is_pool": is_pool,
        "members": member_directory(project),
        "permissions": permissions,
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
        show_error(request, e)
        return redirect("task_list", project.pk)
    return redirect("task_edit", project.pk, task.pk)


def _status_history(task):
    """Status changes of the task from audit events, oldest first."""
    label = dict(Task.Status.choices)
    events = AuditEvent.objects.filter(
        task=task, event_type=AuditEvent.EventType.TASK_STATUS_CHANGED
    ).select_related("actor")
    return [
        {
            "event": event,
            "from_status": event.changes["from_status"],
            "to_status": event.changes["to_status"],
            "from": label[event.changes["from_status"]],
            "to": label[event.changes["to_status"]],
        }
        for event in events.order_by("created_at", "pk")
    ]


def _comment_key(task, to_status):
    """Key of the unsent comment in sessionStorage, one per transition (transition-comment.js)."""
    return f"transitionComment:{task.pk}:{to_status}"


def _action_dialogs(request, project, task, permissions):
    """Buttons and modal forms of the actions the user can take, in display order."""
    if project.is_closed:
        return []
    label = dict(Task.Status.choices)
    dialogs = []
    for to_status in available_transitions(request.user, task, permissions):
        form = TransitionForm(
            initial={"comment": default_comment(task.status, to_status)},
            task=task,
            to_status=to_status,
            can_choose_pool="task.assign" in permissions,
            # Several forms on one page: unique ids keep each label tied to its field.
            auto_id=f"id_{to_status}_%s",
        )
        dialogs.append(
            {
                "id": f"dialog-{to_status}",
                "button": f"→ {label[to_status]}",
                # Cancelling or archiving is secondary; moving the work forward is primary.
                "primary": to_status != Task.Status.CLOSED,
                "title": f"{label[task.status]} → {label[to_status]}",
                "submit": f"Move to {label[to_status]}",
                "action": reverse("task_transition", args=[project.pk, task.pk, to_status]),
                "form": form,
                "comment_key": _comment_key(task, to_status),
            }
        )
    if "task.assign" in permissions:
        for status_set, name, form_class, title in [
            (ASSIGN_STATUSES, "task_assign", AssignForm, "Assign"),
            (TESTER_STATUSES, "task_tester", TesterForm, "Select tester"),
        ]:
            if task.status in status_set:
                dialogs.append(
                    {
                        "id": f"dialog-{name}",
                        "button": title,
                        "primary": False,
                        "title": title,
                        "submit": "Save",
                        "action": reverse(name, args=[project.pk, task.pk]),
                        "form": form_class(task=task, auto_id=f"id_{name}_%s"),
                    }
                )
    return dialogs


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
        "dialogs": _action_dialogs(request, project, task, permissions),
        "history": _status_history(task),
        "release": release_marker(task),
        "members": member_directory(project),
        "comments": task_comments(task),
        "attachments": task_attachments(task),
        "can_comment": can_comment(task),
        "can_remove_attachments": can_remove_attachments(task, permissions),
        # Task files can also be removed by the draft's editors.
        "can_remove_task_files": can_remove_attachments(task, permissions)
        or can_change_task_files(request.user, task, permissions),
        "form": CommentForm(),
    }
    return render(request, "tasks/task_detail.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def task_edit(request, project_id, task_id):
    project, task = _get_task(request, project_id, task_id)
    permissions = member_permissions(request.user, project)
    # Files belong to the draft: only its editors get the file input; later files go
    # into comments. Files posted for another task are never read.
    with_files = can_change_task_files(request.user, task, permissions)
    if request.method == "GET":
        # The service checks POST; GET is checked here so the page is not shown at all.
        if not can_edit_task(request.user, task, permissions):
            raise PermissionDenied
        form = TaskForm(
            initial={
                "title": task.title,
                "description": task.description,
                "priority": task.priority,
                "due_date": task.due_date,
            }
        )
        files_form = TaskAttachmentForm() if with_files else None
    else:
        form = TaskForm(request.POST)
        files_form = TaskAttachmentForm(request.POST, request.FILES) if with_files else None
        if form.is_valid() and (files_form is None or files_form.is_valid()):
            files = files_form.cleaned_data["files"] if files_form else []
            try:
                if files:
                    # Fields and files in one transaction: an error saves neither.
                    add_task_attachments(
                        actor=request.user, task=task, files=files, **form.cleaned_data
                    )
                else:
                    services.update_task(actor=request.user, task=task, **form.cleaned_data)
            except ValidationError as e:
                show_error(request, e, form)
            else:
                messages.success(request, "Task saved.")
                return redirect("task_detail", project.pk, task.pk)
    context = {"project": project, "task": task, "form": form, "files_form": files_form}
    return render(request, "tasks/task_edit.html", context)


@login_required
@require_POST
def task_claim(request, project_id, task_id):
    project, task = _get_task(request, project_id, task_id)
    try:
        services.claim_task(actor=request.user, task=task)
    except ValidationError as e:
        show_error(request, e)
    else:
        messages.success(request, "The task is now assigned to you.")
    return redirect("task_detail", project.pk, task.pk)


@login_required
@require_http_methods(["GET", "POST"])
def task_transition(request, project_id, task_id, to_status):
    project, task = _get_task(request, project_id, task_id)
    if (task.status, to_status) not in TRANSITIONS:
        raise Http404
    permissions = member_permissions(request.user, project)
    # The service checks POST; GET is checked here so the form is not shown at all.
    if not can_transition(request.user, task, to_status, permissions):
        raise PermissionDenied
    form_kwargs = {
        "task": task,
        "to_status": to_status,
        "can_choose_pool": "task.assign" in permissions,
    }
    if request.method == "GET":
        initial = {"comment": default_comment(task.status, to_status)}
        form = TransitionForm(initial=initial, **form_kwargs)
    else:
        form = TransitionForm(request.POST, **form_kwargs)
        if form.is_valid():
            try:
                services.transition_task_status(
                    actor=request.user, task=task, to_status=to_status, **form.cleaned_data
                )
            except ValidationError as e:
                show_error(request, e, form)
            else:
                messages.success(request, "Status changed.")
                return redirect("task_detail", project.pk, task.pk)
    context = {
        "project": project,
        "task": task,
        "form": form,
        "to_label": Task.Status(to_status).label,
        "comment_key": _comment_key(task, to_status),
    }
    return render(request, "tasks/task_transition.html", context)


def _participant_form(request, project_id, task_id, form_class, service, field, title):
    """GET shows the form, POST calls the service; shared by the assign and tester pages."""
    project, task = _get_task(request, project_id, task_id)
    require_permission(request.user, project, "task.assign")
    form = form_class(request.POST if request.method == "POST" else None, task=task)
    if request.method == "POST" and form.is_valid():
        try:
            service(actor=request.user, task=task, **{field: form.cleaned_data[field]})
        except ValidationError as e:
            show_error(request, e, form)
        else:
            messages.success(request, "Saved.")
            return redirect("task_detail", project.pk, task.pk)
    context = {
        "form": form,
        "title": title,
        "project": project,
        "task": task,
        "back_url": reverse("task_detail", args=[project.pk, task.pk]),
        "back_label": task.display_name,
    }
    return render(request, "form.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def task_assign(request, project_id, task_id):
    return _participant_form(
        request, project_id, task_id, AssignForm, services.set_assignee, "user", "Assign"
    )


@login_required
@require_http_methods(["GET", "POST"])
def task_tester(request, project_id, task_id):
    return _participant_form(
        request, project_id, task_id, TesterForm, services.set_tester, "tester", "Select tester"
    )
