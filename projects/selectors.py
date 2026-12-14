"""Membership-scoped querysets: views load projects only through them."""

from django.utils import timezone

from accounts.models import User

from .models import Project, ProjectInvitation, ProjectMembership


def member_projects(user):
    """Projects where the user has an active membership; others respond with 404."""
    return Project.objects.filter(
        memberships__user=user, memberships__status=ProjectMembership.Status.ACTIVE
    )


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
