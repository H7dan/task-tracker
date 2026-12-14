"""Task services: drafts, field editing, claiming, assignment, and status transitions.

Each service runs inside one transaction: lock, load permissions, check, change,
record the audit event. A failed check rolls everything back.
"""

from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from audit.models import AuditEvent
from audit.services import record_event
from projects.access import (
    ensure_project_writable,
    get_active_membership,
    has_role,
    member_permissions,
    require_permission,
)
from projects.models import MembershipRole

from .access import (
    ASSIGN_STATUSES,
    POOL_STATUSES,
    TESTER_STATUSES,
    TRANSITIONS,
    can_edit_task,
    can_transition,
    claim_permission,
)
from .models import Task

EventType = AuditEvent.EventType
Role = MembershipRole.Role
Status = Task.Status

EDITABLE_FIELDS = {"title", "description", "priority", "due_date"}


def _lock_task(task):
    # of=("self",): without it PostgreSQL also locks the joined project row,
    # and every task change in the project would wait for the others.
    return Task.objects.select_for_update(of=("self",)).select_related("project").get(pk=task.pk)


def _for_json(value):
    return value.isoformat() if isinstance(value, date) else value


def _require_role(user, project, role):
    if not has_role(user, project, role):
        raise ValidationError(f"{user} is not an active {role} of this project.")


def _ensure_assignee_active(task):
    # Unreachable in Phase 1, where removal releases tasks; Phase 3 frozen members hit it.
    if task.assignee_id and get_active_membership(task.assignee, task.project) is None:
        raise ValidationError("The task is blocked: its assignee is not an active member.")


def _record_assignment(actor, task, reason, previous, new):
    """Record task.assigned; affected_user is the new user, or the previous one for a pool."""
    record_event(
        EventType.TASK_ASSIGNED,
        project=task.project,
        actor=actor,
        target=task,
        task=task,
        affected_user=new or previous,
        changes={
            "reason": reason,
            "from_user_id": previous.pk if previous else None,
            "to_user_id": new.pk if new else None,
        },
    )


@transaction.atomic
def create_task(actor, project):
    """Create a draft with medium priority assigned to the actor; requires task.create.

    Raises ValidationError for a closed project.
    """
    require_permission(actor, project, "task.create")
    ensure_project_writable(project)
    task = Task.objects.create(project=project, created_by=actor, assignee=actor)
    record_event(EventType.TASK_CREATED, project=project, actor=actor, target=task, task=task)
    return task


@transaction.atomic
def update_task(actor, task, **fields):
    """Change any of EDITABLE_FIELDS; requires task.edit_any or task.edit_own.

    task.edit_own covers tasks the actor created and drafts assigned to the actor.
    Records task.updated with old and new values of changed fields only, and nothing
    when no field changed. Raises ValidationError for a Closed task, a closed project,
    or invalid values, and TypeError for fields outside EDITABLE_FIELDS.
    """
    unknown = set(fields) - EDITABLE_FIELDS
    if unknown:
        raise TypeError(f"Task fields that cannot be edited: {', '.join(sorted(unknown))}.")
    # The lock keeps an edit from slipping in while another request closes the task.
    task = _lock_task(task)
    if not can_edit_task(actor, task, member_permissions(actor, task.project)):
        raise PermissionDenied
    ensure_project_writable(task.project)
    if task.status == Task.Status.CLOSED:
        raise ValidationError("A closed task is read-only until it is reopened.")

    changes = {
        field: {"old": _for_json(getattr(task, field)), "new": _for_json(value)}
        for field, value in fields.items()
        if getattr(task, field) != value
    }
    if not changes:
        return task
    for field in changes:
        setattr(task, field, fields[field])
    task.full_clean()
    task.save(update_fields=[*changes, "updated_at"])
    record_event(
        EventType.TASK_UPDATED,
        project=task.project,
        actor=actor,
        target=task,
        task=task,
        changes=changes,
    )
    return task


@transaction.atomic
def claim_task(actor, task):
    """Make the actor the assignee of a pooled task; the status does not change.

    Draft pool: an unassigned draft, requires task.claim_draft. Development pool:
    unassigned To do or Rework, requires task.claim_development and also sets developer.
    Testing pool: unassigned Ready for testing, requires task.claim_testing and also sets
    tester. Raises ValidationError when the task is not in a pool, for example when
    someone claimed it first, or the project is closed.
    """
    # The lock makes a second claimer wait and then see the task already claimed.
    task = _lock_task(task)
    code = claim_permission(task)
    if code is None:
        raise ValidationError("This task is not in a pool; someone may have claimed it already.")
    if code not in member_permissions(actor, task.project):
        raise PermissionDenied
    ensure_project_writable(task.project)

    task.assignee = actor
    task.assigned_at = timezone.now()
    if task.status in Task.DEVELOPMENT_STATUSES:
        task.developer = actor
    elif task.status in Task.TESTING_STATUSES:
        task.tester = actor
    task.save(update_fields=["assignee", "developer", "tester", "assigned_at", "updated_at"])
    _record_assignment(actor, task, "claim", None, actor)
    return task


@transaction.atomic
def set_assignee(actor, task, user):
    """Replace the participant of an unfinished phase, or send the task to its pool (None).

    Requires task.assign. Development statuses change developer, testing statuses change
    tester; assignee follows. The pool is allowed in To do, Rework, and Ready for testing.
    The new user must hold the developer or tester role of the phase. Choosing the current
    assignee changes nothing and records nothing. Raises ValidationError for a status
    without manager assignment, a missing role, an inactive current assignee, or a closed
    project.
    """
    task = _lock_task(task)
    require_permission(actor, task.project, "task.assign")
    ensure_project_writable(task.project)
    if task.status not in ASSIGN_STATUSES:
        raise ValidationError("The assignee cannot be changed in this status.")
    if user is None and task.status not in POOL_STATUSES:
        raise ValidationError("A task in work needs an assignee; choose another participant.")
    _ensure_assignee_active(task)
    previous = task.assignee
    if previous == user:
        return task

    testing = task.status in Task.TESTING_STATUSES
    if user is not None:
        _require_role(user, task.project, Role.TESTER if testing else Role.DEVELOPER)
    setattr(task, "tester" if testing else "developer", user)
    task.assignee = user
    task.assigned_at = timezone.now()
    task.save(update_fields=["assignee", "developer", "tester", "assigned_at", "updated_at"])
    _record_assignment(actor, task, "assign" if user else "pool", previous, user)
    return task


@transaction.atomic
def set_tester(actor, task, tester):
    """Select the advance tester, or clear it with None; assignee does not change.

    Requires task.assign; allowed in To do, In progress, and Rework. The tester must hold
    the tester role. Choosing the current tester changes nothing and records nothing.
    """
    task = _lock_task(task)
    require_permission(actor, task.project, "task.assign")
    ensure_project_writable(task.project)
    if task.status not in TESTER_STATUSES:
        raise ValidationError("The tester can be selected only before testing.")
    previous = task.tester
    if previous == tester:
        return task
    if tester is not None:
        _require_role(tester, task.project, Role.TESTER)
    task.tester = tester
    task.save(update_fields=["tester", "updated_at"])
    _record_assignment(actor, task, "tester", previous, tester)
    return task


@transaction.atomic
def transition_task_status(
    actor, task, to_status, comment, *, developer=None, tester=None, to_testing_pool=False
):
    """Move the task to to_status and apply the participant changes of the transition.

    Allowed pairs and permissions are in tasks.access.TRANSITIONS. Draft -> To do uses
    developer (None for the development pool) and the optional advance tester.
    to_testing_pool is honored only with task.assign. Records task.status_changed with the
    stripped comment, plus task.assigned when the assignee became another user or a pool.
    Raises ValidationError for a pair outside the table, an empty comment, a missing role,
    an inactive current assignee, or a closed project.
    """
    task = _lock_task(task)
    project = task.project
    permissions = member_permissions(actor, project)
    if (task.status, to_status) not in TRANSITIONS:
        raise ValidationError("This status change is not allowed.")
    if not can_transition(actor, task, to_status, permissions):
        raise PermissionDenied
    ensure_project_writable(project)
    comment = comment.strip()
    if not comment:
        raise ValidationError("A comment is required for a status change.")
    _ensure_assignee_active(task)

    from_status = task.status
    previous = task.assignee
    if to_status == Status.TODO:
        if developer is not None:
            _require_role(developer, project, Role.DEVELOPER)
        if tester is not None:
            _require_role(tester, project, Role.TESTER)
        task.developer, task.tester, task.assignee = developer, tester, developer
    elif to_status == Status.READY_FOR_TESTING:
        # Without a usable tester the task enters the testing pool.
        pool_chosen = to_testing_pool and "task.assign" in permissions
        if pool_chosen or (task.tester and not has_role(task.tester, project, Role.TESTER)):
            task.tester = None
        task.assignee = task.tester
    elif to_status == Status.REWORK:
        # The same developer gets the work back; tester is kept for the next round.
        if task.developer and not has_role(task.developer, project, Role.DEVELOPER):
            task.developer = None
        task.assignee = task.developer
    elif to_status in Task.COMPLETED_STATUSES:
        task.assignee = None
    elif to_status == Status.DRAFT:
        task.assignee, task.developer, task.tester = actor, None, None
    # To do or Rework -> In progress and Ready for testing -> Testing keep the assignee.

    task.status = to_status
    assignee_changed = task.assignee != previous
    if assignee_changed:
        task.assigned_at = timezone.now()
    task.save()
    record_event(
        EventType.TASK_STATUS_CHANGED,
        project=project,
        actor=actor,
        target=task,
        task=task,
        changes={"from_status": from_status, "to_status": to_status, "comment": comment},
    )
    # Production and Closed have no assignee by design; that is not a pool.
    if assignee_changed and to_status not in Task.COMPLETED_STATUSES:
        reason = "assign" if task.assignee else "pool"
        _record_assignment(actor, task, reason, previous, task.assignee)
    return task
