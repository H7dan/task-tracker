# Phase 1: Services

Service functions for Phase 1. Each service follows the sequence in [Architecture](../../architecture.md#transactions-and-locking).

## Conventions

- Services live in `<app>/services.py` and take keyword arguments; the first one is `actor`.
- Permission failures raise `django.core.exceptions.PermissionDenied`; views return 403.
- Invalid input or state raises `django.core.exceptions.ValidationError` with a user-facing message; views show it in the form.
- Views load projects and tasks through membership-scoped querysets first, so non-members get 404 before a service runs.
- Every project write except `reopen_project` calls `ensure_project_writable(project)`.
- Every service records its audit events through `audit.services.record_event()`.
- Emails are sent with `transaction.on_commit()`.
- Every service that changes a task's `assignee`, including sending it to a pool, also sets `assigned_at` to the current time.

## accounts

Implemented in step 1.2. Checks, effects, and errors are in the docstrings.

| Function | Purpose |
|---|---|
| `register_user(username, password) -> User` | Create an account |
| `set_email(actor, email) -> User` | Set, change, or remove the actor's email |
| `send_verification_email(user)` | Email the verification link; also the "resend" action |
| `verify_email(token) -> User` | Confirm the email from a verification link |
| `update_profile(actor, first_name, last_name) -> User` | Change the actor's own names |

Code: [accounts/services.py](../../../accounts/services.py). Account codes are generated in [accounts/account_codes.py](../../../accounts/account_codes.py). Password change and reset use Django's built-in views with `VerifiedEmailPasswordResetForm` from [accounts/forms.py](../../../accounts/forms.py).

### `find_user_by_account_code(code) -> User | None`

Normalizes the input and returns an active user or `None`.

## projects

Implemented in step 1.3. Checks, effects, and errors are in the docstrings.

| Function | Purpose |
|---|---|
| `create_project(actor, name, description="") -> Project` | Create a project; the creator becomes owner with the creator roles |
| `update_project(actor, project, name, description) -> Project` | Change name and description |
| `assign_role(actor, membership, role)` | Give an active member a role |
| `revoke_role(actor, membership, role)` | Take a role from an active member |

Code: [projects/services.py](../../../projects/services.py). Permission helpers are in [projects/access.py](../../../projects/access.py), and `member_projects(user)`, the membership-scoped project queryset, is in [projects/selectors.py](../../../projects/selectors.py).

Step 1.7 extends `revoke_role`: after deleting the role it calls `release_member_tasks(..., cause="role_revoked")` and writes the released task IDs into `role.revoked`, which records an empty list until then.

### `close_project(actor, project)` / `reopen_project(actor, project)`

- Lock: project. Owner only.
- Close: rejects an already closed project and sets `closed_at`. Reopen: rejects an open project and clears `closed_at`.
- Audit: `project.closed` or `project.reopened`.

### `transfer_ownership(actor, project, new_owner)`

- Lock: project. Owner only. `new_owner` must be another active `project_admin`.
- Audit: `project.ownership_transferred`.

### `invite_member(actor, project, account_code) -> ProjectInvitation`

- Requires `project.manage_members`.
- Resolves the user by account code.
- Errors: account not found; user is already an active member; user has a pending invitation to this project.
- An expired open invitation for the same user gets `revoked_at` before the new one is created. An `IntegrityError` from the open-invitation constraint is converted to the "already invited" error.
- Audit: `invitation.created`.

### `revoke_invitation(actor, invitation)`

- Requires `project.manage_members`. The invitation must be pending.
- Audit: `invitation.revoked`.

### `accept_invitation(actor, invitation) -> ProjectMembership`

- Lock: invitation and actor.
- Checks: `invitation.user == actor`, the invitation is pending, the project is writable.
- Creates an active membership or reactivates a `removed` one, with no roles.
- Sets `accepted_at`.
- Audit: `invitation.accepted`, `membership.activated`.

### `get_member_open_tasks(membership) -> QuerySet[Task]`

Returns the member's active tasks where they are `assignee`, `developer`, or `tester`. Used by the removal and leave confirmation pages.

### `remove_member(actor, membership) -> list[Task]`

- Lock: membership. Requires `project.manage_members`. The target is not the owner and is active.
- Sets `status="removed"` and `removed_at`, deletes the roles, and then calls `tasks.services.release_member_tasks(..., cause="removed")`.
- Audit: `membership.removed` with released task IDs.

### `leave_project(actor, project) -> list[Task]`

- Lock: membership. The actor is an active member and not the owner.
- Removes the membership as above with `cause="left"` and emails every active `project_admin` with a verified email.
- Audit: `membership.left`.

## tasks

### `create_task(actor, project) -> Task`

- Requires `task.create`.
- Creates a draft with `medium` priority, `created_by=actor`, and `assignee=actor`.
- Audit: `task.created`.

### `update_task(actor, task, **fields) -> Task`

- Allowed fields: `title`, `description`, `priority`, `due_date`.
- Requires `task.edit_any`, or `task.edit_own` when the actor created the task or is the assignee of the draft.
- Rejects `Closed` tasks.
- Audit: `task.updated` with changed fields only.

### `set_assignee(actor, task, user: User | None) -> Task`

- Lock: task. Requires `task.assign`.
- Allowed statuses: `todo`, `rework`, `ready_for_testing` (user or `None` for the pool); `in_progress`, `testing` (user only).
- Development statuses set `developer` and `assignee`; testing statuses set `tester` and `assignee`.
- The user must have the `developer` or `tester` role required by the phase.
- Rejects the change when the current assignee's membership is not active; Phase 3 adds the administrator path for frozen members.
- Audit: `task.assigned` with reason `assign` or `pool`.

### `set_tester(actor, task, tester: User | None) -> Task`

- Lock: task. Requires `task.assign`. Allowed in `todo`, `in_progress`, and `rework`.
- The tester must hold the `tester` role.
- Audit: `task.assigned` with reason `tester`.

### `claim_task(actor, task) -> Task`

- Lock: task.
- Draft pool (`draft`, no assignee): requires `task.claim_draft`; sets `assignee`.
- Development pool (`todo` or `rework`, no assignee): requires `task.claim_development`; sets `developer` and `assignee`.
- Testing pool (`ready_for_testing`, no assignee): requires `task.claim_testing`; sets `tester` and `assignee`.
- Errors: the task is not in a pool, for example when it was already claimed.
- Audit: `task.assigned` with reason `claim`.

### `transition_task_status(actor, task, to_status, comment, *, developer=None, tester=None, to_testing_pool=False) -> Task`

- Lock: task.
- Validates that the transition is allowed, that the actor has the permission from [the mapping](permissions.md#transition-to-permission), and that the stripped `comment` is not empty.
- Rejects the transition when the current assignee's membership is not active.
- Applies the participant changes from [Assignment rules](../../roles-and-workflow.md#assignment-rules):
  - Draft → To do uses `developer` (or the pool when `None`) and the optional `tester`;
  - In progress → Ready for testing uses `to_testing_pool`, which is honored only for managers;
  - Rework transitions return the task to `developer` when that user still has an active developer role;
  - Production and Closed clear `assignee`;
  - Closed → Draft sets `assignee=actor` and clears `developer` and `tester`.
- Audit: `task.status_changed`, plus `task.assigned` when the transition changed the assignee to a different user or to a pool.

### `release_member_tasks(actor, membership, cause) -> list[Task]`

- Called only inside `remove_member`, `leave_project`, and `revoke_role` transactions, after the membership's roles have changed.
- Locks the member's active tasks with `select_for_update()`, after the membership lock held by the caller.
- Applies the release table from [Task release](../../roles-and-workflow.md#task-release), using the roles the membership still holds.
- Status changes are written as `task.status_changed` with the release comment for the `cause`. Assignment changes are written as `task.assigned` with reason `release` and the `cause`.

## Task list querysets

In `tasks/selectors.py`:

- `project_tasks(user, project)` returns the project's tasks when the user is an active member, otherwise an empty queryset.
- Filters applied on top: `my` (default), `all`, `draft_pool`, `development_pool`, `testing_pool`, `completed`, as defined in [Task visibility](../../roles-and-workflow.md#task-visibility).
- `with_release_marker(queryset)` annotates each task with its latest `task.assigned` event; when its reason is `release`, the page shows the previous assignee and the `cause`.

## audit

Implemented in step 1.3: `record_event(event_type, project, actor, target, *, affected_user=None, changes=None) -> AuditEvent` in [audit/services.py](../../../audit/services.py). Step 1.5 adds the `task` keyword argument.

### `project_events_visible_to(user, project) -> QuerySet[AuditEvent]`

- Returns every event for members with `project.view_full_audit`.
- Returns events with a task or with `affected_user=user` for other active members.
- Returns an empty queryset for non-members.
- Ordered by `-created_at`.
