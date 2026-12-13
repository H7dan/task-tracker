from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from . import services
from .access import get_active_membership, get_permissions, require_permission
from .forms import InviteForm, ProjectForm, RolesForm
from .models import ProjectMembership
from .selectors import member_projects, pending_invitations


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
            form.add_error(None, e)
        else:
            return redirect("project_detail", project.pk)
    return render(request, "accounts/form.html", {"form": form, "title": "Create project"})


@login_required
def project_detail(request, project_id):
    project = _get_project(request, project_id)
    # Step 1.5 points this to the task list.
    return redirect("project_members", project.pk)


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
                form.add_error(None, e)
            else:
                messages.success(request, "Project settings saved.")
                return redirect("project_settings", project.pk)
    return render(request, "accounts/form.html", {"form": form, "title": "Project settings"})


@login_required
def project_members(request, project_id):
    project = _get_project(request, project_id)
    permissions = get_permissions(get_active_membership(request.user, project))
    can_manage_roles = "project.manage_roles" in permissions and not project.is_closed
    memberships = (
        project.memberships.filter(status=ProjectMembership.Status.ACTIVE)
        .select_related("user")
        .prefetch_related("roles")
        .order_by("user__first_name", "user__last_name", "user__account_code")
    )
    for membership in memberships:
        membership.role_names = [r.get_role_display() for r in membership.roles.all()]
        if can_manage_roles:
            # auto_id keeps checkbox ids unique when one page has a form per member.
            membership.roles_form = RolesForm(
                initial={"roles": [r.role for r in membership.roles.all()]},
                auto_id=f"id_m{membership.pk}_%s",
            )
    context = {"project": project, "memberships": memberships, "permissions": permissions}
    if "project.manage_members" in permissions and not project.is_closed:
        context["invite_form"] = InviteForm()
        context["invitations"] = pending_invitations(project=project).select_related(
            "user", "invited_by"
        )
    return render(request, "projects/members.html", context)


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
        messages.error(request, e.messages[0])
    else:
        messages.success(request, f"Roles of {membership.user} saved.")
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
        invitation = services.invite_member(
            actor=request.user, project=project, account_code=form.cleaned_data["account_code"]
        )
    except ValidationError as e:
        messages.error(request, e.messages[0])
    else:
        messages.success(request, f"{invitation.user} has been invited.")
    return redirect("project_members", project.pk)


@login_required
@require_POST
def project_invitation_revoke(request, project_id, invitation_id):
    project = _get_project(request, project_id)
    invitation = get_object_or_404(project.invitations, pk=invitation_id)
    try:
        services.revoke_invitation(actor=request.user, invitation=invitation)
    except ValidationError as e:
        messages.error(request, e.messages[0])
    else:
        messages.success(request, f"The invitation of {invitation.user} has been revoked.")
    return redirect("project_members", project.pk)
