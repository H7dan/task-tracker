# Phase 4: Services

Service functions for Phase 4. The [Phase 1 conventions](../phase-1/services.md#conventions) apply, except that emails are no longer sent with `send_mail` in `transaction.on_commit()`: services create outgoing emails with `queue_email`, which sends them after the commit ([Email](../../architecture.md#email)). Recipients and triggers follow [Email notifications](../../requirements.md#email-notifications-phase-4); subjects and texts are in [Phase 4 pages](pages.md#emails).

## notifications

`notifications/services.py`, step 4.1.

### queue_email(user, kind, subject, template, context) -> OutgoingEmail | None

Called inside the transaction of the change.

- Checks: returns `None` without a row when the preference field of `kind` is off, or the user has no address of the state `kind` needs (verified for notifications, unverified for `verify_email`). The callers decide who the recipients are and leave the actor out.
- Effects: renders `<template>.txt` and `<template>.html` with `context` plus `profile_url`, the absolute profile URL for the footer link to the switches; creates the `OutgoingEmail`; registers `transaction.on_commit(lambda: deliver(email.pk))`.

### deliver(email_id) -> bool

Runs in its own transaction; returns whether the email was sent.

- Locks the row with `select_for_update(skip_locked=True)`; a missing or locked row returns `False`, because another sender has it.
- Reads the address from the user. When it no longer has the state `kind` needs, the row is deleted without sending.
- Sends `EmailMultiAlternatives` with the text body and the HTML alternative to that one address, from `DEFAULT_FROM_EMAIL`.
- Success deletes the row. Any exception from sending increases `attempts` and logs a warning with the kind, the row ID, the attempt number, and the exception class, never the address; at `MAX_ATTEMPTS` the row is deleted and an error is logged instead. The exception is not raised further.

### send_pending_emails() -> (sent, failed, dropped)

Deletes rows older than `MAX_AGE` with an error log record each, then calls `deliver` for every remaining row, oldest first. The management command `manage.py send_pending_emails` calls it and prints the three counts.

## accounts

| Function | Change | Step |
|---|---|---|
| `set_email(actor, email)` | Deletes the user's waiting `verify_email` rows, then queues the new verification email instead of sending it after the commit | 4.1 |
| `send_verification_email(user)` | Queues a `verify_email` with `queue_email`; the resend view wraps it in `transaction.atomic()` | 4.1 |
| `update_email_preferences(actor, **switches) -> User` | New. Saves the six switches of [Phase 4 models](models.md#accountsuser) for the actor only; unknown names raise `TypeError` | 4.2 |

Password reset keeps Django's view and gets the HTML layout through its `html_email_template_name` (step 4.1).

## projects

| Function | Change | Step |
|---|---|---|
| `leave_project(actor, project)` | Queues `member_left` for every active project administrator instead of calling `send_mail` | 4.1 |
| `invite_member(actor, project, account_code)` | Queues `invitation` for the invited user | 4.2 |
| `_end_membership(...)` | Deletes the member's `TaskSubscription` rows for tasks of the project, in the same transaction | 4.3 |

## tasks

Step 4.2. After the save and the audit events, inside the same transaction, the recipient is skipped when it is the actor:

| Function | Email |
|---|---|
| `transition_task_status`, Draft → To do with a developer | `task_assigned` to the developer |
| `set_assignee` with a user | `task_assigned` to that developer or tester |
| `transition_task_status` to `Rework` with an assignee | `rework` to the developer, with the transition comment |
| `transition_task_status` to `Ready for testing` with an assignee | `testing` to the tester, with the transition comment |

A task that enters a pool has no assignee and sends nothing. `claim_task`, `set_tester`, and `release_member_tasks` send nothing.

## comments

Step 4.3, in `comments/services.py`.

### follow_task(actor, task) -> TaskSubscription and unfollow_task(actor, task)

- Lock: `lock_task(task)`.
- Checks: active membership, otherwise `PermissionDenied`; `can_comment(task)`, otherwise `ValidationError` ("The task is closed." or "The project is closed."). `unfollow_task` by the current assignee raises `ValidationError("The assignee always receives comment emails.")`.
- Effects: `follow_task` creates the row or returns the existing one; `unfollow_task` deletes it, and does nothing when there is none. No audit event.

### add_comment

`_create_comment` also creates the author's `TaskSubscription` when missing, then queues `comment` for every recipient of `comment_recipients(task, author)`.

### Selectors

`comments/selectors.py`:

- `comment_recipients(task, author)`: the assignee and the users with a `TaskSubscription` for the task, without the author and duplicates;
- `is_following(user, task)`: for the button on the task page.
