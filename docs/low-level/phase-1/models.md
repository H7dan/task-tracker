# Phase 1: Models

Field types for Phase 1. Business rules are defined in [Data model](../../data-model.md) and [Roles and task workflow](../../roles-and-workflow.md).

Conventions:

- Foreign keys to domain objects and users use `on_delete=PROTECT`, because domain records are never deleted. The exception is `MembershipRole`, whose rows are deleted when a role is revoked.
- Timestamps use `DateTimeField` with `USE_TZ = True`.
- Choices use `models.TextChoices`.

## accounts.User

Extends `AbstractUser`, which provides `username`, `first_name`, `last_name`, `password`, `is_active`, `is_staff`, `is_superuser`, `date_joined`, and `last_login`.

| Field | Type |
|---|---|
| `email` | `EmailField(blank=True)`, stored lowercase, not unique |
| `email_verified_at` | `DateTimeField(null=True, blank=True)` |
| `account_code` | `CharField(max_length=11, unique=True, editable=False)` |

- `USERNAME_FIELD = "username"`, `REQUIRED_FIELDS = []`.
- Constraint: `CheckConstraint(condition=Q(email_verified_at__isnull=True) | ~Q(email=""), name="verified_email_not_empty")`.
- Index: `email`, used by the password-reset lookup.
- `account_code` alphabet: `ABCDEFGHJKMNPQRSTUVWXYZ23456789` (no `I`, `L`, `O`, `0`, `1`). Stored with the dash as `XXXXX-XXXXX`. Input is normalized by trimming, uppercasing, and inserting the dash when it is missing.

## projects.Project

| Field | Type |
|---|---|
| `name` | `CharField(max_length=200)` |
| `description` | `TextField(blank=True)` |
| `created_by` | `ForeignKey(User, PROTECT, related_name="created_projects")` |
| `owner` | `ForeignKey(User, PROTECT, related_name="owned_projects")` |
| `closed_at` | `DateTimeField(null=True, blank=True)` |
| `created_at` | `DateTimeField(auto_now_add=True)` |
| `updated_at` | `DateTimeField(auto_now=True)` |

Property `is_closed` returns `closed_at is not None`.

The `company` field is added in Phase 3.

## projects.ProjectMembership

| Field | Type |
|---|---|
| `project` | `ForeignKey(Project, PROTECT, related_name="memberships")` |
| `user` | `ForeignKey(User, PROTECT, related_name="project_memberships")` |
| `status` | `CharField(max_length=10, choices=Status)`: `active`, `removed` |
| `activated_at` | `DateTimeField()` |
| `removed_at` | `DateTimeField(null=True, blank=True)` |

Constraints:

- `UniqueConstraint(fields=["project", "user"])`.
- `CheckConstraint`: `(status="active" AND removed_at IS NULL) OR (status="removed" AND removed_at IS NOT NULL)`.

Index: `(project, status)`.

The `frozen` status and `frozen_at` are added in Phase 3.

## projects.MembershipRole

| Field | Type |
|---|---|
| `membership` | `ForeignKey(ProjectMembership, CASCADE, related_name="roles")` |
| `role` | `CharField(max_length=20, choices=Role)`: `project_admin`, `manager`, `task_creator`, `developer`, `tester`, `observer` |

Constraint: `UniqueConstraint(fields=["membership", "role"])`.

## projects.ProjectInvitation

| Field | Type |
|---|---|
| `project` | `ForeignKey(Project, PROTECT, related_name="invitations")` |
| `user` | `ForeignKey(User, PROTECT, related_name="project_invitations")` |
| `invited_by` | `ForeignKey(User, PROTECT, related_name="+")` |
| `created_at` | `DateTimeField(auto_now_add=True)` |
| `expires_at` | `DateTimeField()`, set from the expiration period in [Data model](../../data-model.md#projectinvitation) |
| `accepted_at` | `DateTimeField(null=True, blank=True)` |
| `revoked_at` | `DateTimeField(null=True, blank=True)` |

Constraints:

```python
models.UniqueConstraint(
    fields=["project", "user"],
    condition=Q(accepted_at__isnull=True, revoked_at__isnull=True),
    name="one_open_project_invitation",
)
models.CheckConstraint(
    condition=Q(accepted_at__isnull=True) | Q(revoked_at__isnull=True),
    name="project_invitation_not_accepted_and_revoked",
)
```

Index: `(user, expires_at)`.

Property `is_pending` returns true when the invitation is open and `expires_at` is in the future.

## tasks.Task

| Field | Type |
|---|---|
| `project` | `ForeignKey(Project, PROTECT, related_name="tasks")` |
| `title` | `CharField(max_length=200, blank=True)` |
| `description` | `TextField(blank=True)` |
| `status` | `CharField(max_length=20, choices=Status, default=DRAFT)` |
| `priority` | `CharField(max_length=10, choices=Priority, default=MEDIUM)` |
| `created_by` | `ForeignKey(User, PROTECT, related_name="created_tasks")` |
| `assignee` | `ForeignKey(User, PROTECT, null=True, blank=True, related_name="assigned_tasks")` |
| `developer` | `ForeignKey(User, PROTECT, null=True, blank=True, related_name="developed_tasks")` |
| `tester` | `ForeignKey(User, PROTECT, null=True, blank=True, related_name="tested_tasks")` |
| `due_date` | `DateField(null=True, blank=True)` |
| `assigned_at` | `DateTimeField(default=timezone.now)` |
| `created_at` | `DateTimeField(auto_now_add=True)` |
| `updated_at` | `DateTimeField(auto_now=True)` |

`Meta.ordering = ["-assigned_at"]`.

`Status` values: `draft`, `todo`, `in_progress`, `ready_for_testing`, `testing`, `rework`, `production`, `closed`.

`Priority` values: `low`, `medium`, `high`, `critical`.

Class-level sets used by services and filters:

- `ACTIVE_STATUSES`: `draft`, `todo`, `in_progress`, `ready_for_testing`, `testing`, `rework`;
- `DEVELOPMENT_STATUSES`: `todo`, `in_progress`, `rework`;
- `TESTING_STATUSES`: `ready_for_testing`, `testing`;
- `COMPLETED_STATUSES`: `production`, `closed`.

Property `display_name` returns `title` or `f"Task #{id}"`.

Check constraint enforcing participant invariants:

```python
models.CheckConstraint(
    name="task_participants_match_status",
    condition=(
        Q(status="draft", developer__isnull=True, tester__isnull=True)
        | Q(status__in=["todo", "rework"], assignee__isnull=False, assignee=F("developer"))
        | Q(status__in=["todo", "rework"], assignee__isnull=True, developer__isnull=True)
        | Q(status="in_progress", assignee__isnull=False, assignee=F("developer"))
        | Q(status="ready_for_testing", assignee__isnull=False, assignee=F("tester"))
        | Q(status="ready_for_testing", assignee__isnull=True, tester__isnull=True)
        | Q(status="testing", assignee__isnull=False, assignee=F("tester"))
        | Q(status__in=["production", "closed"], assignee__isnull=True)
    ),
)
```

Every `assignee=F(...)` branch also requires `assignee__isnull=False`, because SQL `NULL = x` is unknown and a CHECK constraint accepts unknown. The database checks only relations between columns. Role and membership checks for the assigned users stay in services.

Indexes: `(project, status)`, `(assignee, status)`, `(developer, status)`, `(tester, status)`.

## audit.AuditEvent

| Field | Type |
|---|---|
| `event_type` | `CharField(max_length=50, choices=EventType)` |
| `project` | `ForeignKey(Project, PROTECT, related_name="audit_events")` |
| `task` | `ForeignKey(Task, PROTECT, null=True, blank=True, related_name="audit_events")` |
| `actor` | `ForeignKey(User, PROTECT, null=True, blank=True, related_name="+")` |
| `affected_user` | `ForeignKey(User, PROTECT, null=True, blank=True, related_name="+")` |
| `target_type` | `CharField(max_length=50)`, model label such as `tasks.task` |
| `target_id` | `PositiveBigIntegerField()` |
| `changes` | `JSONField(default=dict)` |
| `created_at` | `DateTimeField(auto_now_add=True)` |

`save()` raises an error when the object already exists, and `delete()` always raises an error. The default manager uses an `AuditEventQuerySet` whose `update()`, `bulk_update()`, and `delete()` also raise errors, because bulk operations bypass the model methods. Together they keep events from being changed through the ORM, including bulk actions in Django Admin.

In Phase 3, `project` becomes nullable, `company` is added, and a check constraint requires exactly one of them.

Indexes: `(project, event_type, created_at)`, `(task, created_at)`, `(affected_user, created_at)`, `(target_type, target_id, created_at)`.

### Phase 1 event types

| Code | Target | `affected_user` | `changes` |
|---|---|---|---|
| `project.created` | project | — | `name`, `roles` given to the creator |
| `project.updated` | project | — | changed fields with old and new values |
| `project.closed` / `project.reopened` | project | — | — |
| `project.ownership_transferred` | project | new owner | `from_user_id`, `to_user_id` |
| `invitation.created` / `invitation.revoked` | invitation | invitee | `expires_at` |
| `invitation.accepted` | invitation | invitee | — |
| `membership.activated` | membership | member | `reactivated` (bool) |
| `membership.removed` / `membership.left` | membership | member | `released_task_ids` |
| `role.assigned` | membership | member | `role` |
| `role.revoked` | membership | member | `role`, `released_task_ids` |
| `task.created` | task | — | — |
| `task.updated` | task | — | changed fields with old and new values |
| `task.assigned` | task | new or previous assignee | `reason` (`assign`, `pool`, `claim`, `release`, `tester`), `from_user_id`, `to_user_id`; for `release` also `cause` (`removed`, `left`, `role_revoked`) |
| `task.status_changed` | task | — | `from_status`, `to_status`, `comment` |

Task events always set `task`.
