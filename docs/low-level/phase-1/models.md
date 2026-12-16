# Phase 1: Models

Field types for Phase 1. Business rules are defined in [Data model](../../data-model.md) and [Roles and task workflow](../../roles-and-workflow.md).

Conventions:

- Foreign keys to domain objects and users use `on_delete=PROTECT`, because domain records are never deleted. The exception is `MembershipRole`, whose rows are deleted when a role is revoked.
- Timestamps use `DateTimeField` with `USE_TZ = True`.
- Choices use `models.TextChoices`.

## accounts.User

Implemented in steps 1.1, 1.2, and 1.9: extends `AbstractUser` with `email` (not unique), `email_verified_at`, and `account_code`, plus the case-insensitive username and verified-email constraints. Since step 1.9 `first_name` has no default and `__str__` shows the name without the account code; migration `0003` cleared the old `Anonymous` default. Field types, constraints, and indexes are in [accounts/models.py](../../../accounts/models.py); the account-code format and normalization are in [accounts/account_codes.py](../../../accounts/account_codes.py).

## projects.Project, ProjectMembership, MembershipRole

Implemented in steps 1.3 and 1.9: `Project` with the `is_closed` property, `ProjectMembership` with the `active` and `removed` statuses and the member `number` (migration `0003` numbered existing memberships in `id` order), the unique `(project, user)` and `(project, number)` pairs, the status and `removed_at` check constraint, and the `(project, status)` index, and `MembershipRole` with the six roles and the unique `(membership, role)` pair. Field types and constraints are in [projects/models.py](../../../projects/models.py).

The `company` field (Phase 3) and the `frozen` status with `frozen_at` (Phase 3) are added later.

## projects.ProjectInvitation

Implemented in step 1.4: the fields, the `one_open_project_invitation` partial unique constraint, the `project_invitation_not_accepted_and_revoked` check constraint, the `(user, expires_at)` index, and the `is_open` and `is_pending` properties. Field types and constraints are in [projects/models.py](../../../projects/models.py).

## tasks.Task

Implemented in step 1.5: the fields, the `Status` and `Priority` choices, the `ACTIVE_STATUSES`, `DEVELOPMENT_STATUSES`, `TESTING_STATUSES`, and `COMPLETED_STATUSES` sets, the `display_name` property, `Meta.ordering = ["-assigned_at"]`, the four `(…, status)` indexes, and the `task_participants_match_status` check constraint. The constraint checks only relations between columns and requires both columns of every `assignee=F(...)` comparison to be non-null, because SQL `NULL = x` is unknown and a CHECK constraint accepts unknown. Role and membership checks for the assigned users stay in services. Field types and the constraint are in [tasks/models.py](../../../tasks/models.py).

## audit.AuditEvent

Implemented in steps 1.3 and 1.5: the model with the `task` field and its `(task, created_at)` index, the full Phase 1 `EventType` catalog, the append-only `save()` and `delete()`, and the `AuditEventQuerySet` that blocks `update()`, `bulk_update()`, and `delete()`. Field types and indexes are in [audit/models.py](../../../audit/models.py).

In Phase 3, `project` becomes nullable, `company` is added, and a check constraint requires exactly one of them.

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
| `task.assigned` | task | new or previous assignee | `reason` (`assign`, `pool`, `claim`, `release`, `tester`), `from_user_id`, `to_user_id`; for `release` also `cause` (`removed`, `left`, `role_revoked`), plus `field` (`developer` or `tester`) when only that field was cleared and the assignee did not change |
| `task.status_changed` | task | — | `from_status`, `to_status`, `comment` |

Task events always set `task`.
