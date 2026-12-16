"""Read access to audit events: who sees which part of a log."""

from django.db.models import Q

from projects.access import get_active_membership, get_permissions

from .models import AuditEvent


def project_events_visible_to(user, project):
    """The project's events the user may see, newest first.

    Members with project.view_full_audit see every event; other active members see
    task events and events where they are affected_user; non-members see none.
    """
    membership = get_active_membership(user, project)
    if membership is None:
        return AuditEvent.objects.none()
    events = AuditEvent.objects.filter(project=project)
    if "project.view_full_audit" not in get_permissions(membership):
        events = events.filter(Q(task__isnull=False) | Q(affected_user=user))
    return events.order_by("-created_at", "-pk")
