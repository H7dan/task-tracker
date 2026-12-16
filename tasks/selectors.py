"""Membership-scoped task querysets: views load tasks only through them."""

from django.db.models import Case, F, OuterRef, Prefetch, Q, Subquery, Value, When
from django.db.models.functions import NullIf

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


# Filter tabs of the task list, as defined in "Task visibility" of roles-and-workflow.md.
FILTERS = {
    "my": "My tasks",
    "all": "All",
    "draft_pool": "Draft pool",
    "development_pool": "Development pool",
    "testing_pool": "Testing pool",
    "completed": "Completed",
}
DEFAULT_FILTER = "my"


def filter_tasks(tasks, user, name):
    """Narrow tasks to one filter tab; filters never grant access, so pass project_tasks()."""
    if name == "my":
        return tasks.filter(
            Q(assignee=user) | Q(developer=user) | Q(tester=user),
            status__in=Task.ACTIVE_STATUSES,
        )
    pools = {
        "draft_pool": [Task.Status.DRAFT],
        "development_pool": [Task.Status.TODO, Task.Status.REWORK],
        "testing_pool": [Task.Status.READY_FOR_TESTING],
    }
    if name in pools:
        return tasks.filter(status__in=pools[name], assignee__isnull=True)
    if name == "completed":
        return tasks.filter(status__in=Task.COMPLETED_STATUSES)
    return tasks


def _rank(field, values):
    """Position of the field's value in values, to sort by meaning instead of alphabet."""
    return Case(*(When(**{field: value}, then=Value(i)) for i, value in enumerate(values)))


# Sort keys of the list columns. Each maps to the expressions to order by, ascending.
SORTS = {
    # Untitled tasks are shown as "Task #<id>"; NULLIF moves them to the end like empty dates.
    "title": [NullIf("title", Value(""))],
    "status": [_rank("status", Task.Status.values)],
    "priority": [_rank("priority", Task.Priority.values)],
    # Members without a name are shown as "Member N", so the member number comes last.
    "assignee": [
        F("assignee__first_name"),
        F("assignee__last_name"),
        Subquery(
            ProjectMembership.objects.filter(
                project=OuterRef("project"), user=OuterRef("assignee")
            ).values("number")
        ),
    ],
    "due_date": [F("due_date")],
    "since": [F("assigned_at")],
}
DEFAULT_SORT = "-since"


def sort_tasks(tasks, sort):
    """Order by a SORTS key, "-" prefix for descending; empty values always come last.

    pk breaks ties, so a task never moves between pages while the data stays the same.
    """
    descending = sort.startswith("-")
    expressions = [*SORTS[sort.removeprefix("-")], F("pk")]
    if descending:
        return tasks.order_by(*(e.desc(nulls_last=True) for e in expressions))
    return tasks.order_by(*(e.asc(nulls_last=True) for e in expressions))


def _assignee_events():
    """task.assigned events that changed the assignee, newest first.

    The advance tester selection and the release of the developer or tester field
    (which carry "field") do not change the assignee, so they are skipped.
    """
    return (
        AuditEvent.objects.filter(event_type=AuditEvent.EventType.TASK_ASSIGNED)
        .exclude(changes__reason="tester")
        .exclude(changes__has_key="field")
        .select_related("affected_user")
        .order_by("-created_at", "-pk")
    )


def with_release_marker(tasks):
    """Load the latest assignee event of every listed task in one extra query.

    release_marker() then reads it from the task instead of querying per row.
    """
    return tasks.prefetch_related(
        Prefetch("audit_events", queryset=_assignee_events()[:1], to_attr="_assignee_events")
    )


def release_marker(task):
    """The previous assignee and cause while a released task still waits in its pool.

    The marker stays until someone claims the task or is assigned to it, because only
    events that changed the assignee count (see _assignee_events).
    """
    if claim_permission(task) is None:
        return None
    if hasattr(task, "_assignee_events"):  # prefetched by with_release_marker()
        event = next(iter(task._assignee_events), None)
    else:
        event = _assignee_events().filter(task=task).first()
    if event is None or event.changes["reason"] != "release":
        return None
    return {"user": event.affected_user, "cause": RELEASE_CAUSES[event.changes["cause"]]}
