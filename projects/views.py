from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from config.errors import show_error
from tasks.models import Task
from tasks.selectors import member_open_tasks, open_tasks_by_member
from tasks.services import release_plan

from . import services
from .access import get_active_membership, get_permissions, require_permission
from .forms import InviteForm, ProjectForm, RolesForm, TransferForm
from .models import ProjectMembership
from .selectors import member_directory, member_projects, pending_invitations

POOL_NAMES = {
    Task.Status.DRAFT: "draft pool",
    Task.Status.TODO: "development pool",
    Task.Status.REWORK: "development pool",
    Task.Status.READY_FOR_TESTING: "testing pool",
}


def _get_project(request, project_id):
    # 404, not 403, for non-members: the project's existence is not revealed.
    return get_object_or_404(member_projects(request.user), pk=project_id)


@login_required
def project_list(request):
    projects = member_projects(request.user).order_by("name")
    context = {
        "projects": projects,
        "invitation_count": pending_invitations(user=request.user).count(),
    }
    return render(request, "projects/project_list.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def project_create(request):
    form = ProjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            project = services.create_project(actor=request.user, **form.cleaned_data)
        except ValidationError as e:
            show_error(request, e, form)
        else:
            return redirect("project_detail", project.pk)
    context = {
        "form": form,
        "title": "Create project",
        "back_url": reverse("project_list"),
        "back_label": "Projects",
    }
    return render(request, "form.html", context)


@login_required
def project_detail(request, project_id):
    project = _get_project(request, project_id)
    return redirect("task_list", project.pk)


@login_required
@require_http_methods(["GET", "POST"])
def project_settings(request, project_id):
    project = _get_project(request, project_id)
    if request.method == "GET":
        # The service checks POST; GET is checked here so the page is not shown at all.
        require_permission(request.user, project, "project.edit_settings")
        form = ProjectForm(initial={"name": project.name, "description": project.description})
    else:
        form = ProjectForm(request.POST)
        if form.is_valid():
            try:
                services.update_project(actor=request.user, project=project, **form.cleaned_data)
            except ValidationError as e:
                show_error(request, e, form)
            else:
                messages.success(request, "Project settings saved.")
                return redirect("project_settings", project.pk)
    context = {"project": project, "form": form, "is_owner": project.owner_id == request.user.pk}
    if context["is_owner"] and not project.is_closed:
        context["transfer_form"] = TransferForm(project=project)
    return render(request, "projects/settings.html", context)


def _owner_action(request, project_id, service, done):
    """POST handler of close, reopen, and transfer: call the service, report, go to settings."""
    project = _get_project(request, project_id)
    try:
        service(project)
    except ValidationError as e:
        show_error(request, e)
    else:
        messages.success(request, done)
    return redirect("project_settings", project.pk)


@login_required
@require_POST
def project_close(request, project_id):
    return _owner_action(
        request,
        project_id,
        lambda project: services.close_project(actor=request.user, project=project),
        "The project is closed.",
    )


@login_required
@require_POST
def project_reopen(request, project_id):
    return _owner_action(
        request,
        project_id,
        lambda project: services.reopen_project(actor=request.user, project=project),
        "The project is reopened.",
    )


@login_required
@require_POST
def project_transfer(request, project_id):
    def transfer(project):
        form = TransferForm(request.POST, project=project)
        if not form.is_valid():
            raise ValidationError("Choose another project administrator.")
        services.transfer_ownership(
            actor=request.user, project=project, new_owner=form.cleaned_data["new_owner"]
        )

    return _owner_action(request, project_id, transfer, "Ownership transferred.")


def _release_result(task, plan):
    """What the release does to the task, in words, for the confirmation pages."""
    if "assignee" in plan:
        status = plan.get("status", task.status)
        pool = POOL_NAMES[status]
        if "status" in plan:
            return f"Moves to {Task.Status(status).label} in the {pool}"
        return f"Goes to the {pool}"
    cleared = [field for field in ("developer", "tester") if field in plan]
    return f"{' and '.join(cleared).capitalize()} cleared"


def _release_dialog(dialog_id, button, title, action, tasks, user):
    """A removal or leave dialog: the open tasks and what the release does to each.

    The member keeps no roles after removal or leaving, so every open task is released.
    """
    rows = [
        {"task": task, "result": _release_result(task, release_plan(task, user, set()))}
        for task in tasks
    ]
    return {"id": dialog_id, "button": button, "title": title, "action": action, "rows": rows}


@login_required
@require_POST
def project_member_remove(request, project_id, membership_id):
    # Confirmed in a dialog on the members page that lists the member's open tasks.
    project = _get_project(request, project_id)
    membership = get_object_or_404(
        project.memberships.select_related("user"),
        pk=membership_id,
        status=ProjectMembership.Status.ACTIVE,
    )
    try:
        services.remove_member(actor=request.user, membership=membership)
    except ValidationError as e:
        show_error(request, e)
    else:
        label = member_directory(project)[membership.user_id].label
        messages.success(request, f"{label} has been removed.")
    return redirect("project_members", project.pk)


@login_required
@require_POST
def project_leave(request, project_id):
    # Confirmed in a dialog on the members page that lists the actor's open tasks.
    project = _get_project(request, project_id)
    try:
        services.leave_project(actor=request.user, project=project)
    except ValidationError as e:
        show_error(request, e)
        return redirect("project_members", project.pk)
    messages.success(request, f"You have left {project.name}.")
    return redirect("project_list")


@login_required
def project_members(request, project_id):
    project = _get_project(request, project_id)
    permissions = get_permissions(get_active_membership(request.user, project))
    can_manage_roles = "project.manage_roles" in permissions and not project.is_closed
    memberships = (
        project.memberships.filter(status=ProjectMembership.Status.ACTIVE)
        .select_related("user")
        .prefetch_related("roles")
        .order_by("number")
    )
    can_remove = "project.manage_members" in permissions and not project.is_closed
    members = member_directory(project)
    tasks_by_member = open_tasks_by_member(project)
    # The viewer's own row comes first; sorted() is stable, so the others keep the number order.
    memberships = sorted(memberships, key=lambda m: m.user_id != request.user.pk)
    for membership in memberships:
        membership.label = members[membership.user_id].label
        membership.role_names = [r.get_role_display() for r in membership.roles.all()]
        if can_manage_roles:
            # auto_id keeps checkbox ids unique when one page has a form per member.
            membership.roles_form = RolesForm(
                initial={"roles": [r.role for r in membership.roles.all()]},
                auto_id=f"id_m{membership.pk}_%s",
            )
        user = membership.user
        tasks = tasks_by_member.get(user.pk, [])
        # The owner can be neither removed nor leave; one's own membership ends with Leave.
        if project.is_closed or user.pk == project.owner_id:
            continue
        if user.pk == request.user.pk:
            membership.leave_dialog = _release_dialog(
                "dialog-leave",
                "Leave project",
                f"Leave {project.name}",
                reverse("project_leave", args=[project.pk]),
                tasks,
                user,
            )
        elif can_remove:
            membership.remove_dialog = _release_dialog(
                f"dialog-remove-{membership.pk}",
                "Remove",
                f"Remove {membership.label}",
                reverse("project_member_remove", args=[project.pk, membership.pk]),
                tasks,
                user,
            )
    context = {
        "project": project,
        "memberships": memberships,
        "members": members,
        "permissions": permissions,
    }
    if "project.manage_members" in permissions and not project.is_closed:
        context["invite_form"] = InviteForm()
        context["invitations"] = pending_invitations(project=project).select_related(
            "user", "invited_by"
        )
    return render(request, "projects/members.html", context)


@login_required
def member_card(request, project_id, number):
    """Profile card of a member, active or former; member-card.js shows it in a dialog."""
    project = _get_project(request, project_id)
    members = member_directory(project)
    membership = next((m for m in members.values() if m.number == number), None)
    if membership is None:
        raise Http404
    context = {"project": project, "membership": membership, "members": members}
    if membership.status == ProjectMembership.Status.ACTIVE:
        context["role_names"] = [r.get_role_display() for r in membership.roles.all()]
        context["open_task_count"] = member_open_tasks(membership).count()
    return render(request, "projects/member_card.html", context)


@login_required
@require_POST
def project_member_roles(request, project_id, membership_id):
    project = _get_project(request, project_id)
    membership = get_object_or_404(project.memberships, pk=membership_id)
    form = RolesForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Unknown role selected.")
        return redirect("project_members", project.pk)

    current = set(membership.roles.values_list("role", flat=True))
    wanted = set(form.cleaned_data["roles"])
    try:
        # One transaction: either every checkbox change is saved or none.
        with transaction.atomic():
            for role in sorted(wanted - current):
                services.assign_role(actor=request.user, membership=membership, role=role)
            for role in sorted(current - wanted):
                services.revoke_role(actor=request.user, membership=membership, role=role)
    except ValidationError as e:
        show_error(request, e)
    else:
        label = member_directory(project)[membership.user_id].label
        messages.success(request, f"Roles of {label} saved.")
    return redirect("project_members", project.pk)


@login_required
@require_POST
def project_invite(request, project_id):
    project = _get_project(request, project_id)
    form = InviteForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter an account code.")
        return redirect("project_members", project.pk)
    try:
        services.invite_member(
            actor=request.user, project=project, account_code=form.cleaned_data["account_code"]
        )
    except ValidationError as e:
        show_error(request, e)
    else:
        # The invitee is not a member yet, so there is no member name to show.
        messages.success(request, "The invitation has been sent.")
    return redirect("project_members", project.pk)


@login_required
@require_POST
def project_invitation_revoke(request, project_id, invitation_id):
    project = _get_project(request, project_id)
    invitation = get_object_or_404(project.invitations, pk=invitation_id)
    try:
        services.revoke_invitation(actor=request.user, invitation=invitation)
    except ValidationError as e:
        show_error(request, e)
    else:
        messages.success(request, "The invitation has been revoked.")
    return redirect("project_members", project.pk)
