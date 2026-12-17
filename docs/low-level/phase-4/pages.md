# Phase 4: Pages

Phase 4 adds a profile section, a button on the task page, and the emails. The access legend, POST and CSRF rules, and member names from [Phase 1 pages](../phase-1/pages.md) apply; pages use the shared stylesheet. Who receives which email is defined in [Email notifications](../../requirements.md#email-notifications-phase-4).

## Profile

`/accounts/profile/` gets an **Email notifications** section after Email, a panel closed by default like the status history on the task page (step 4.2):

- Content: six checkboxes, one per [preference field](models.md#accountsuser), labeled "Invitations to projects", "Tasks assigned to me", "My tasks returned to rework", "Tasks sent to me for testing", "New comments on tasks I follow or am assigned to", and "Members leaving my projects (administrators)", and a Save button.
- Without a confirmed email the section stays editable and shows the note "Emails are sent only to a confirmed address."
- Saving shows the banner "Email preferences saved."

## Task page

`/projects/<id>/tasks/<task_id>/` gets a follow control next to the Comments heading, which gets `id="comments"` (step 4.3):

- shown while `can_comment(task)` is true; otherwise nothing is shown;
- the assignee sees the note "You receive comment emails as the assignee." instead of a button;
- other members see a secondary button "Follow comments", or "Unfollow comments" while `is_following(user, task)` is true. No confirmation dialog: the action is easy to undo.

## URLs

| URL | Access | Content and actions |
|---|---|---|
| `/accounts/profile/notifications/` | User | POST only; saves the user's switches through `update_email_preferences` and redirects to the profile. Step 4.2 |
| `/projects/<id>/tasks/<task_id>/follow/` | Member | POST only; follows and redirects to the task page at `#comments` with the banner "You follow the comments of this task." An error is shown there in the error dialog. Step 4.3 |
| `/projects/<id>/tasks/<task_id>/unfollow/` | Member | POST only; stops following and redirects like follow, with the banner "You no longer follow the comments of this task." Step 4.3 |

Each URL is added to the URL test in `config/test_urls.py` in its step.

## Emails

Every email uses the shared layout: `templates/emails/base.html` and `templates/emails/base.txt` (step 4.1). The layout shows the content, then a footer with "Task Manager"; notifications add "Change which emails you receive:" with the profile link. The HTML version uses inline styles, because mail programs ignore style sheets, and every value is escaped as on pages. Members are named as on project pages ([Requirements](../../requirements.md#users-and-accounts)); a task as `Task #<id>` in subjects and by its display name in the text. Each email has one main link.

| Kind | Subject | Content | Link | Step |
|---|---|---|---|---|
| `verify_email` | Confirm your email | The current text of `accounts/emails/verify_email.txt` | Verification link | 4.1 |
| password reset | Task Manager password reset | The current text of `accounts/emails/password_reset.txt` | Reset link | 4.1 |
| `member_left` | `<member> left <project>` | The current text of `projects/emails/member_left.txt` | Project members page | 4.1 |
| `invitation` | `Invitation to <project>` | "<inviter> invited you to the project <project>." with the inviter's name when they have one, otherwise "You were invited to the project <project>."; the expiry time | Pending invitations page | 4.2 |
| `task_assigned` | `Task #<id> assigned to you — <project>` | "<actor> assigned you <task> in <project>." and the status | Task page | 4.2 |
| `rework` | `Task #<id> returned to rework — <project>` | "<actor> returned <task> to rework:" and the transition comment | Task page | 4.2 |
| `testing` | `Task #<id> is ready for testing — <project>` | "<actor> sent <task> to you for testing:" and the transition comment | Task page | 4.2 |
| `comment` | `New comment on Task #<id> — <project>` | "<author> commented on <task>:", the comment text with its line breaks, and "N files attached" when it has files, without their names | The comment on the task page | 4.3 |

## Mail catcher

In development every email arrives in Mailpit at http://localhost:8025 (step 4.1); README.md explains it next to the storage console.
