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

### `register_user(username, password) -> User`

- Validates the password with `validate_password()` and checks username uniqueness.
- Creates the user with a generated account code; retries generation up to 5 times on a uniqueness conflict.
- Errors: duplicate username, weak password.

### `set_email(actor, email) -> User`

- Normalizes the email to lowercase and saves it on the actor. An empty value removes the email.
- Clears `email_verified_at` when the address changes and sends the verification email.

### `send_verification_email(user)`

Builds a signed token with `django.core.signing.dumps({"user_id": ..., "email": ...})` and emails the verification link to `user.email`. Also used for the "resend" action.

### `verify_email(token) -> User`

- Loads the token with the `max_age` from [Architecture](../../architecture.md#email).
- Sets `email_verified_at` only when the token email still equals the user's current email.
- Errors: invalid or expired token, email changed since the link was sent.

### `update_profile(actor, first_name, last_name) -> User`

Updates the actor's own names. Password change and reset use Django's built-in views; the reset form subclasses `PasswordResetForm` and overrides `get_users()` to return only users whose email is verified.

### `generate_account_code() -> str`

Returns `XXXXX-XXXXX` built with `secrets.choice()` from the alphabet in [models](models.md#accountsuser).

### `find_user_by_account_code(code) -> User | None`

Normalizes the input and returns an active user or `None`.

## projects

### `create_project(actor, name, description="") -> Project`

- Creates the project with `created_by` and `owner` set to the actor.
- Creates an active membership with `project_admin`, `manager`, and `task_creator`.
- Audit: `project.created`.

### `update_project(actor, project, name, description) -> Project`

- Requires `project.edit_settings`.
- Audit: `project.updated` with changed fields only; no event when nothing changed.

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

### `assign_role(actor, membership, role)` / `revoke_role(actor, membership, role)`

- Requires `project.manage_roles`. The membership must be active.
- Assign rejects a role that is already held. Revoke rejects revoking `project_admin` from the owner.
- Revoke locks the membership, deletes the role, and then calls `release_member_tasks(..., cause="role_revoked")`.
- Audit: `role.assigned`, or `role.revoked` with released task IDs.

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

### `record_event(event_type, project, actor, target, *, task=None, affected_user=None, changes=None) -> AuditEvent`

Derives `target_type` and `target_id` from `target`. It is called only inside service transactions.

### `project_events_visible_to(user, project) -> QuerySet[AuditEvent]`

- Returns every event for members with `project.view_full_audit`.
- Returns events with a task or with `affected_user=user` for other active members.
- Returns an empty queryset for non-members.
- Ordered by `-created_at`.
