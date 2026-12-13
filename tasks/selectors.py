"""Membership-scoped task querysets: views load tasks only through them."""

from projects.models import ProjectMembership

from .models import Task


def project_tasks(user, project):
    """The project's tasks when the user is an active member, otherwise none.

    Sorted by assigned_at, newest first (Task.Meta.ordering).
    """
    return Task.objects.filter(
        project=project,
        project__memberships__user=user,
        project__memberships__status=ProjectMembership.Status.ACTIVE,
    )
