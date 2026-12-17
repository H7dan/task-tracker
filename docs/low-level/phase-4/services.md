# Phase 4: Services

Service functions for Phase 4. The [Phase 1 conventions](../phase-1/services.md#conventions) apply, except that emails are no longer sent with `send_mail` in `transaction.on_commit()`: services create outgoing emails with `queue_email`, which sends them after the commit ([Email](../../architecture.md#email)). Recipients and triggers follow [Email notifications](../../requirements.md#email-notifications-phase-4); subjects and texts are in [Phase 4 pages](pages.md#emails).

## notifications

Implemented in steps 4.1 and 4.2: `queue_email`, `deliver`, and `send_pending_emails` in [notifications/services.py](../../../notifications/services.py), and the command `manage.py send_pending_emails`. Their checks and effects, including the switch check, are in the docstrings.

## accounts

`update_email_preferences` in [accounts/services.py](../../../accounts/services.py) saves the actor's switches since step 4.2. `set_email` and `send_verification_email` use the outbox since step 4.1; the password reset email has its HTML version through `html_email_template_name` and is still sent by Django's view.

## projects

`leave_project` queues `member_left` for every active project administrator since step 4.1, and `invite_member` queues `invitation` for the invited user since step 4.2.

| Function | Change | Step |
|---|---|---|
| `_end_membership(...)` | Deletes the member's `TaskSubscription` rows for tasks of the project, in the same transaction | 4.3 |

## tasks

Implemented in step 4.2: `set_assignee` and `transition_task_status` queue `task_assigned`, `rework`, and `testing` to the new assignee through `_notify_assignee` in [tasks/services.py](../../../tasks/services.py); `TRANSITION_EMAILS` there lists which transition sends which email.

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
