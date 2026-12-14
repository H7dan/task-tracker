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
| `find_user_by_account_code(code) -> User \| None` | Find an active user for an invitation (step 1.4) |

Code: [accounts/services.py](../../../accounts/services.py). Account codes are generated in [accounts/account_codes.py](../../../accounts/account_codes.py). Password change and reset use Django's built-in views with `VerifiedEmailPasswordResetForm` from [accounts/forms.py](../../../accounts/forms.py).

## projects

Implemented in steps 1.3, 1.4, and 1.7. Checks, effects, and errors are in the docstrings.

| Function | Purpose |
|---|---|
| `create_project(actor, name, description="") -> Project` | Create a project; the creator becomes owner with the creator roles |
| `update_project(actor, project, name, description) -> Project` | Change name and description |
| `assign_role(actor, membership, role)` | Give an active member a role |
| `revoke_role(actor, membership, role)` | Take a role from an active member and release the tasks that needed it |
| `invite_member(actor, project, account_code) -> ProjectInvitation` | Invite a user by account code |
| `revoke_invitation(actor, invitation)` | Revoke a pending invitation |
| `accept_invitation(actor, invitation) -> ProjectMembership` | Accept one's own invitation; creates or reactivates a membership without roles |
| `close_project(actor, project)` / `reopen_project(actor, project)` | Owner closes or reopens the project |
| `transfer_ownership(actor, project, new_owner)` | Owner hands the project to another active `project_admin` |
| `remove_member(actor, membership) -> list[Task]` | Remove an active member other than the owner and release their tasks |
| `leave_project(actor, project) -> list[Task]` | End one's own membership, release the tasks, and email the project administrators |

Code: [projects/services.py](../../../projects/services.py). Permission helpers are in [projects/access.py](../../../projects/access.py), and `member_projects(user)`, the membership-scoped project queryset, `pending_invitations(user=None, project=None)`, and `role_holders(project, role)` are in [projects/selectors.py](../../../projects/selectors.py).

## tasks

Implemented in steps 1.5, 1.6, and 1.7. Checks, effects, and errors are in the docstrings.

| Function | Purpose |
|---|---|
| `create_task(actor, project) -> Task` | Create a draft assigned to the creator |
| `update_task(actor, task, **fields) -> Task` | Change title, description, priority, and due date; locks the task |
| `claim_task(actor, task) -> Task` | Claim a task from the draft, development, or testing pool |
| `set_assignee(actor, task, user: User \| None) -> Task` | Manager reassignment or sending to the pool |
| `set_tester(actor, task, tester: User \| None) -> Task` | Select or clear the advance tester |
| `transition_task_status(actor, task, to_status, comment, *, developer=None, tester=None, to_testing_pool=False) -> Task` | Change the status and apply the participant changes of the transition |
| `release_plan(task, user, roles) -> dict` | The field changes the release would make; changes nothing, so the removal and leave dialogs show them in advance |
| `release_member_tasks(actor, membership, cause) -> list[Task]` | Apply the release to the member's active tasks; called only by `remove_member`, `leave_project`, and `revoke_role` |

Code: [tasks/services.py](../../../tasks/services.py). The transition table `TRANSITIONS` and the contextual checks `can_edit_task`, `claim_permission`, `can_transition`, and `available_transitions`, shared by services and views, are in [tasks/access.py](../../../tasks/access.py). Choices of active role holders come from `role_holders(project, role)` in [projects/selectors.py](../../../projects/selectors.py).

During a transition, `task.assigned` is recorded with reason `assign` when the assignee became another user and `pool` when the task entered a pool; clearing the assignee for Production or Closed records nothing.

## Task list querysets

`project_tasks(user, project)` (step 1.5), `member_open_tasks(membership)`, and `release_marker(task)` (step 1.7) are in [tasks/selectors.py](../../../tasks/selectors.py). Step 1.8 adds on top of them:

- Filters: `my` (default), `all`, `draft_pool`, `development_pool`, `testing_pool`, `completed`, as defined in [Task visibility](../../roles-and-workflow.md#task-visibility).
- Sorting: `sort` is one of `title`, `status`, `priority`, `assignee`, `due_date`, `since` (default), with a `-` prefix for descending; `priority` uses a `Case` expression for importance order, `due_date` puts empty dates last, and `pk` breaks ties so pagination stays stable.
- `with_release_marker(queryset)` annotates each pooled task with the same event `release_marker(task)` uses on the task page: the latest `task.assigned` event without `field` and with a reason other than `tester`; when its reason is `release`, the list shows the previous assignee and the `cause`.

## audit

Implemented in step 1.3: `record_event(event_type, project, actor, target, *, affected_user=None, changes=None) -> AuditEvent` in [audit/services.py](../../../audit/services.py); step 1.5 added the `task` keyword argument.

### `project_events_visible_to(user, project) -> QuerySet[AuditEvent]`

- Returns every event for members with `project.view_full_audit`.
- Returns events with a task or with `affected_user=user` for other active members.
- Returns an empty queryset for non-members.
- Ordered by `-created_at`.
