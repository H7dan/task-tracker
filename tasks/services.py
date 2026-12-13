"""Task services: draft creation, field editing, and claiming.

Each service runs inside one transaction: lock, load permissions, check, change,
record the audit event. A failed check rolls everything back.
"""

from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from audit.models import AuditEvent
from audit.services import record_event
from projects.access import ensure_project_writable, member_permissions, require_permission

from .access import can_edit_task, claim_permission
from .models import Task

EventType = AuditEvent.EventType

EDITABLE_FIELDS = {"title", "description", "priority", "due_date"}


def _lock_task(task):
    # of=("self",): without it PostgreSQL also locks the joined project row,
    # and every task change in the project would wait for the others.
    return Task.objects.select_for_update(of=("self",)).select_related("project").get(pk=task.pk)


def _for_json(value):
    return value.isoformat() if isinstance(value, date) else value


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

    Draft pool: an unassigned draft, requires task.claim_draft. Raises ValidationError
    when the task is not in a pool, for example when someone claimed it first, or the
    project is closed.
    """
    # The lock makes a second claimer wait and then see the task already claimed.
    task = _lock_task(task)
    code = claim_permission(task)
    if code is None:
        raise ValidationError("This task is not in a pool; someone may have claimed it already.")
    if code not in member_permissions(actor, task.project):
        raise PermissionDenied
    ensure_project_writable(task.project)

    previous_id = task.assignee_id
    task.assignee = actor
    task.assigned_at = timezone.now()
    task.save(update_fields=["assignee", "assigned_at", "updated_at"])
    record_event(
        EventType.TASK_ASSIGNED,
        project=task.project,
        actor=actor,
        target=task,
        task=task,
        affected_user=actor,
        changes={"reason": "claim", "from_user_id": previous_id, "to_user_id": actor.pk},
    )
    return task
