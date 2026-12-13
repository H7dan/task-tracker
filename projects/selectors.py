"""Membership-scoped querysets: views load projects only through them."""

from .models import Project, ProjectMembership


def member_projects(user):
    """Projects where the user has an active membership; others respond with 404."""
    return Project.objects.filter(
        memberships__user=user, memberships__status=ProjectMembership.Status.ACTIVE
    )
