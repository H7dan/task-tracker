# Phase 4: Services

Service functions for Phase 4. The [Phase 1 conventions](../phase-1/services.md#conventions) apply, except that emails are no longer sent with `send_mail` in `transaction.on_commit()`: services create outgoing emails with `queue_email`, which sends them after the commit ([Email](../../architecture.md#email)). Recipients and triggers follow [Email notifications](../../requirements.md#email-notifications-phase-4); subjects and texts are in [Phase 4 pages](pages.md#emails).

## notifications

Implemented in steps 4.1 and 4.2: `queue_email`, `deliver`, and `send_pending_emails` in [notifications/services.py](../../../notifications/services.py), and the command `manage.py send_pending_emails`. Their checks and effects, including the switch check, are in the docstrings.

## accounts

`update_email_preferences` in [accounts/services.py](../../../accounts/services.py) saves the actor's switches since step 4.2. `set_email` and `send_verification_email` use the outbox since step 4.1; the password reset email has its HTML version through `html_email_template_name` and is still sent by Django's view.

## projects

`leave_project` queues `member_left` for every active project administrator since step 4.1, and `invite_member` queues `invitation` for the invited user since step 4.2. Since step 4.3 `_end_membership` deletes the member's comment follows in the project.

## tasks

Implemented in step 4.2: `set_assignee` and `transition_task_status` queue `task_assigned`, `rework`, and `testing` to the new assignee through `_notify_assignee` in [tasks/services.py](../../../tasks/services.py); `TRANSITION_EMAILS` there lists which transition sends which email, and `task_url` builds the task link of task and comment emails.

## comments

Implemented in step 4.3 in [comments/services.py](../../../comments/services.py): `follow_task` and `unfollow_task`, which share the checks of adding a comment, and `add_comment`, which makes the author a follower and queues `comment` through `_notify_comment`. The selectors `comment_recipients` and `is_following` are in [comments/selectors.py](../../../comments/selectors.py). Checks and errors are in the docstrings.
