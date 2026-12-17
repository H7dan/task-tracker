"""Membership-scoped querysets: views load projects only through them."""

from collections import Counter

from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import User

from .models import Project, ProjectInvitation, ProjectMembership


def member_projects(user):
    """Projects where the user has an active membership; others respond with 404."""
    return Project.objects.filter(
        memberships__user=user, memberships__status=ProjectMembership.Status.ACTIVE
    )


def get_member_project(user, project_id):
    """The project of a URL; 404, not 403, for non-members, so its existence is not revealed."""
    return get_object_or_404(member_projects(user), pk=project_id)


def pending_invitations(user=None, project=None):
    """Open, unexpired invitations of a user or a project, soonest to expire first."""
    invitations = ProjectInvitation.objects.filter(
        accepted_at__isnull=True, revoked_at__isnull=True, expires_at__gt=timezone.now()
    )
    if user is not None:
        invitations = invitations.filter(user=user)
    if project is not None:
        invitations = invitations.filter(project=project)
    return invitations.order_by("expires_at")


def role_holders(project, role):
    """Active members holding the role, by username: choices for developer and tester."""
    return User.objects.filter(
        project_memberships__project=project,
        project_memberships__status=ProjectMembership.Status.ACTIVE,
        project_memberships__roles__role=role,
    ).order_by("username")


def member_directory(project):
    """Every membership of the project, active or former, by user id, with a label.

    One query for the names of a whole page. The label follows the display rule in
    docs/requirements.md: the name, "Member N" without one, and "Name (#N)" when
    several members share the name. Former members stay, because history shows them.
    """
    memberships = list(project.memberships.select_related("user"))
    name_counts = Counter(m.user.get_full_name() for m in memberships)
    for membership in memberships:
        name = membership.user.get_full_name()
        if not name:
            membership.label = f"Member {membership.number}"
        elif name_counts[name] > 1:
            membership.label = f"{name} (#{membership.number})"
        else:
            membership.label = name
    return {m.user_id: m for m in memberships}


def member_label(project, user):
    """The user's label in the project, for messages about one member; "This user" outside it."""
    membership = member_directory(project).get(user.pk)
    return membership.label if membership else "This user"
