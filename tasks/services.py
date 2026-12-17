"""Task services: drafts, field editing, claiming, assignment, and status transitions.

Each service runs inside one transaction: lock, load permissions, check, change,
record the audit event. A failed check rolls everything back.
"""

from datetime import date

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from audit.models import AuditEvent
from audit.services import record_event
from notifications.models import OutgoingEmail
from notifications.services import queue_email
from projects.access import (
    ensure_project_writable,
    has_role,
    lock_project,
    member_permissions,
    require_permission,
)
from projects.models import MembershipRole
from projects.selectors import member_label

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
from .selectors import RELEASE_CAUSES, member_open_tasks

EventType = AuditEvent.EventType
Role = MembershipRole.Role
Status = Task.Status
Kind = OutgoingEmail.Kind

EDITABLE_FIELDS = {"title", "description", "priority", "due_date"}

# Roles an assignee needs in each active status (docs/roles-and-workflow.md).
ASSIGNEE_ROLES = {
    Status.DRAFT: {Role.TASK_CREATOR, Role.MANAGER},
    **{status: {Role.DEVELOPER} for status in Task.DEVELOPMENT_STATUSES},
    **{status: {Role.TESTER} for status in Task.TESTING_STATUSES},
}
# A released task in work steps back to the status of its pool.
RELEASED_STATUS = {Status.IN_PROGRESS: Status.TODO, Status.TESTING: Status.READY_FOR_TESTING}

# Subject and template of each task email (docs/low-level/phase-4/pages.md, Emails).
TASK_EMAILS = {
    Kind.TASK_ASSIGNED: ("Task #{id} assigned to you — {project}", "tasks/emails/task_assigned"),
    Kind.REWORK: ("Task #{id} returned to rework — {project}", "tasks/emails/rework"),
    Kind.TESTING: ("Task #{id} is ready for testing — {project}", "tasks/emails/testing"),
}
# The email a transition sends to the task's new assignee; To do is reached only from Draft.
TRANSITION_EMAILS = {
    Status.TODO: Kind.TASK_ASSIGNED,
    Status.REWORK: Kind.REWORK,
    Status.READY_FOR_TESTING: Kind.TESTING,
}


def lock_task(task):
    """Lock the project, then the task; returns the current task with its locked project.

    The project lock queues the write with closing and with a member's removal or role
    revocation, so a user joining the task cannot be missed by the release. The task lock
    comes second, in the same order everywhere, so it cannot deadlock.
    """
    project = lock_project(task.project)
    task = Task.objects.select_for_update(of=("self",)).get(pk=task.pk)
    task.project = project
    return task


def _for_json(value):
    return value.isoformat() if isinstance(value, date) else value


def _require_role(user, project, role):
    if not has_role(user, project, role):
        role_label = Role(role).label
        raise ValidationError(
            f"{member_label(project, user)} does not have the {role_label} role in this project."
        )


def _record_assignment(actor, task, reason, previous, new, **extra):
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
            **extra,
        },
    )


def task_url(task):
    """The task page's full address, for links in emails."""
    return settings.SITE_URL + reverse("task_detail", args=[task.project_id, task.pk])


def _notify_assignee(actor, task, kind, comment=""):
    """Queue the kind's email to the task's assignee; none for a pool or the actor's own task.

    Called after the save in the change's transaction, so a rollback leaves no email.
    """
    recipient = task.assignee
    if recipient is None or recipient == actor:
        return
    subject, template = TASK_EMAILS[kind]
    queue_email(
        recipient,
        kind,
        subject.format(id=task.pk, project=task.project.name),
        template,
        {
            "actor": member_label(task.project, actor),
            "task": task,
            "comment": comment,
            "url": task_url(task),
        },
    )


@transaction.atomic
def create_task(actor, project):
    """Create a draft with medium priority assigned to the actor; requires task.create.

    Raises ValidationError for a closed project.
    """
    project = lock_project(project)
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
    task = lock_task(task)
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
    task = lock_task(task)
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
    without manager assignment, a missing role, or a closed project.
    """
    task = lock_task(task)
    require_permission(actor, task.project, "task.assign")
    ensure_project_writable(task.project)
    if task.status not in ASSIGN_STATUSES:
        raise ValidationError("The assignee cannot be changed in this status.")
    if user is None and task.status not in POOL_STATUSES:
        raise ValidationError("A task in work needs an assignee; choose another participant.")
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
    _notify_assignee(actor, task, Kind.TASK_ASSIGNED)
    return task


@transaction.atomic
def set_tester(actor, task, tester):
    """Select the advance tester, or clear it with None; assignee does not change.

    Requires task.assign; allowed in To do, In progress, and Rework. The tester must hold
    the tester role. Choosing the current tester changes nothing and records nothing.
    Raises ValidationError for a status after development, a missing role, or a closed
    project.
    """
    task = lock_task(task)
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
    or a closed project.
    """
    task = lock_task(task)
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
    if to_status in TRANSITION_EMAILS:
        _notify_assignee(actor, task, TRANSITION_EMAILS[to_status], comment)
    return task


def release_plan(task, user, roles):
    """Field values the task gets when the user keeps only these roles; {} for no change.

    Pure: changes nothing, so the removal and leave pages can show the result in advance.
    Implements the table in docs/roles-and-workflow.md (Task release).
    """
    if task.status not in Task.ACTIVE_STATUSES:
        return {}
    plan = {}
    if task.assignee_id == user.pk and not roles & ASSIGNEE_ROLES[task.status]:
        plan["assignee"] = None
        if task.status in RELEASED_STATUS:
            plan["status"] = RELEASED_STATUS[task.status]
    if task.developer_id == user.pk and Role.DEVELOPER not in roles:
        plan["developer"] = None
    if task.tester_id == user.pk and Role.TESTER not in roles:
        plan["tester"] = None
    return plan


@transaction.atomic
def release_member_tasks(actor, membership, cause):
    """Send the member's tasks to pools when the roles they still hold are not enough.

    Called by remove_member, leave_project, and revoke_role after the membership's roles
    have changed, inside their transaction and after their membership lock. Records
    task.status_changed with the release comment and task.assigned with reason release
    and the cause; a cleared developer or tester of a task that keeps its assignee is
    recorded with "field". Returns the changed tasks.
    """
    user = membership.user
    roles = set(membership.roles.values_list("role", flat=True))
    comment = f"Released: {RELEASE_CAUSES[cause]}"
    released = []
    # Lock order: project and membership (held by the caller), then tasks, as in every service.
    for task in member_open_tasks(membership).select_for_update(of=("self",)):
        plan = release_plan(task, user, roles)
        if not plan:
            continue
        from_status = task.status
        # The field that moves together with the assignee in this phase.
        paired = "tester" if from_status in Task.TESTING_STATUSES else "developer"
        for field, value in plan.items():
            setattr(task, field, value)
        if "assignee" in plan:
            task.assigned_at = timezone.now()
        task.save()
        released.append(task)

        if "status" in plan:
            record_event(
                EventType.TASK_STATUS_CHANGED,
                project=task.project,
                actor=actor,
                target=task,
                task=task,
                changes={"from_status": from_status, "to_status": task.status, "comment": comment},
            )
        if "assignee" in plan:
            _record_assignment(actor, task, "release", user, None, cause=cause)
        for field in ("developer", "tester"):
            if field in plan and not ("assignee" in plan and field == paired):
                _record_assignment(actor, task, "release", user, None, cause=cause, field=field)
    return released
