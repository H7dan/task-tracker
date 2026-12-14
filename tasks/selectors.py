"""Membership-scoped task querysets: views load tasks only through them."""

from django.db.models import Q

from audit.models import AuditEvent
from projects.models import ProjectMembership

from .access import claim_permission
from .models import Task

# Release causes of task.assigned events, as shown in the release marker and comments.
RELEASE_CAUSES = {
    "removed": "member removed",
    "left": "member left",
    "role_revoked": "role revoked",
}


def project_tasks(user, project):
    """The project's tasks when the user is an active member, otherwise none.

    Sorted by assigned_at, newest first (Task.Meta.ordering).
    """
    return Task.objects.filter(
        project=project,
        project__memberships__user=user,
        project__memberships__status=ProjectMembership.Status.ACTIVE,
    )


def member_open_tasks(membership):
    """Active tasks of the project where the member is assignee, developer, or tester."""
    user = membership.user_id
    return Task.objects.filter(
        Q(assignee=user) | Q(developer=user) | Q(tester=user),
        project=membership.project_id,
        status__in=Task.ACTIVE_STATUSES,
    ).order_by("pk")


def open_tasks_by_member(project):
    """Active tasks of the project grouped by participant: {user_id: [tasks]}, one query.

    Same tasks as member_open_tasks() for every member at once, for the members page.
    """
    by_member = {}
    tasks = Task.objects.filter(project=project, status__in=Task.ACTIVE_STATUSES).order_by("pk")
    for task in tasks:
        for user_id in {task.assignee_id, task.developer_id, task.tester_id} - {None}:
            by_member.setdefault(user_id, []).append(task)
    return by_member


def release_marker(task):
    """The previous assignee and cause while a released task still waits in its pool.

    Only events that changed the assignee count: the advance tester selection and the
    release of the developer or tester field (which carry "field") are skipped, so the
    marker stays until someone claims the task or is assigned to it.
    """
    if claim_permission(task) is None:
        return None
    event = (
        AuditEvent.objects.filter(task=task, event_type=AuditEvent.EventType.TASK_ASSIGNED)
        .exclude(changes__reason="tester")
        .exclude(changes__has_key="field")
        .select_related("affected_user")
        .order_by("-created_at", "-pk")
        .first()
    )
    if event is None or event.changes["reason"] != "release":
        return None
    return {"user": event.affected_user, "cause": RELEASE_CAUSES[event.changes["cause"]]}
