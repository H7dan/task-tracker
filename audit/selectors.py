"""Read access to audit events: who sees which part of a log."""

from django.db.models import Q

from projects.access import member_permissions
from projects.models import ProjectMembership

from .models import AuditEvent


def project_events_visible_to(user, project):
    """The project's events the user may see, newest first.

    Members with project.view_full_audit see every event; other active members see
    task events and events where they are affected_user; non-members see none.
    """
    # The membership condition is part of the query, as in tasks.selectors.project_tasks.
    events = AuditEvent.objects.filter(
        project=project,
        project__memberships__user=user,
        project__memberships__status=ProjectMembership.Status.ACTIVE,
    )
    if "project.view_full_audit" not in member_permissions(user, project):
        events = events.filter(Q(task__isnull=False) | Q(affected_user=user))
    return events.order_by("-created_at", "-pk")
