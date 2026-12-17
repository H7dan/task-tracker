# Phase 1: Pages

Server-rendered pages for Phase 1. Every page except the public account pages requires a signed-in user. The verified-email reminder from [Requirements](../../requirements.md#users-and-accounts) is a banner in the base template. The navigation of every page has a light and dark theme toggle; the choice is kept in [browser storage](../../architecture.md#browser-storage).

Users are shown as described in [Requirements](../../requirements.md#users-and-accounts). On project pages every member name, including names inside the audit log and the task history, is a link to the member's profile card; the card opens in a dialog of the current page and is a page of its own without JavaScript.

Access legend:

- **Public** — anyone;
- **User** — any signed-in user;
- **Member** — active member of the project; non-members get 404;
- a permission code or **Owner** — required in addition to membership, otherwise the action is hidden and the server refuses it as described in [Error handling](../../architecture.md#error-handling).

All state-changing actions use POST with CSRF protection. Lists are paginated by 50 items. Actions that are hard to undo ask for confirmation in a modal dialog of the page before they are sent; removal and leaving use their own dialog with the open tasks, the others share one question dialog: log out, revoke an invitation, remove a member, leave a project, transfer ownership, close and reopen a project. For removing a member, leaving, transferring ownership, and closing a project, the confirming button stays disabled for 5 seconds after the dialog opens and shows the seconds left, so a reflex click cannot confirm them.

## Accounts

| URL | Access | Content and actions |
|---|---|---|
| `/accounts/register/` | Public | Login and password form; on success signs the user in and redirects to the profile. While typing, the browser shows password length, digits-only, and match problems and blocks submission until they are fixed; the server repeats every check |
| `/accounts/verify-email/<token>/` | Public | GET shows a Confirm button and changes nothing, because mail scanners open links automatically; POST confirms the email and redirects to the profile |
| `/accounts/login/` | Public | Django `LoginView`; on success redirects to the project list, or to `next` |
| `/accounts/logout/` | User | POST only |
| `/accounts/password-reset/…` | Public | Django built-in reset views with a form limited to verified emails; always answers with the same message |
| `/accounts/password-change/…` | User | Django built-in change views |
| `/accounts/profile/` | User | Shows the account code with a copy button; edits first and last name; email block with the verification state and a Resend button |
| `/accounts/profile/email/` | User | POST; sets or removes the email and sends the verification link |
| `/accounts/profile/email/resend/` | User | POST; resends the verification link for the current unverified email |
| `/invitations/` | User | Pending invitations with project name, the inviter's name when they have one, and expiry; Accept button |
| `/invitations/<id>/accept/` | Invitee | POST; redirects to the project |

## Projects

| URL | Access | Content and actions |
|---|---|---|
| `/` | User | Redirects to `/projects/` |
| `/projects/` | User | Projects with active membership; closed ones are marked; Create button; link to pending invitations with a count |
| `/projects/new/` | User | Name and description form |
| `/projects/<id>/` | Member | Redirects to the task list |
| `/projects/<id>/settings/` | `project.edit_settings` or Owner | Edit name and description while the project is open; owner block: transfer ownership and close while open, reopen while closed |
| `/projects/<id>/close/`, `/projects/<id>/reopen/` | Owner | POST from the settings page; closes or reopens the project |
| `/projects/<id>/transfer/` | Owner | POST from the settings page; the new owner is chosen among the other active project administrators |
| `/projects/<id>/members/` | Member | Active members, the user's own row first, then by member number; each row has the name and action buttons. Pending invitations show the invitee's name or `Invited user`, without the account code. With `project.manage_members`: the invite-by-account-code field above the list, pending invitations with Revoke below it, and a Remove button for each member other than the owner and the user. A Roles button per member opens a dialog: role checkboxes with `project.manage_roles`, where revoking a role releases tasks per [Task release](../../roles-and-workflow.md#task-release), and a read-only role list otherwise. Leave button in the user's own row for non-owners. Remove and Leave open a dialog with the member's open tasks and the release result; the dialog is the confirmation. Membership actions are hidden in a closed project |
| `/projects/<id>/invitations/` | `project.manage_members` | POST; invites the user with the entered account code and redirects to the members page |
| `/projects/<id>/invitations/<invitation_id>/revoke/` | `project.manage_members` | POST; revokes a pending invitation of this project |
| `/projects/<id>/members/<number>/` | Member | Profile card of the member with this [member number](../../data-model.md#projectmembership), active or former: name, project roles, joining date (`activated_at`), and open task count; a former member's card shows only the name and "No longer a member" |
| `/projects/<id>/members/<membership_id>/roles/` | `project.manage_roles` | POST; applies the member's checked roles through `assign_role` and `revoke_role` in one transaction, so either every change is saved or none |
| `/projects/<id>/members/<membership_id>/remove/` | `project.manage_members` | POST only, from the members page dialog; removes and redirects to the members page |
| `/projects/<id>/leave/` | Member, not Owner | POST only, from the members page dialog; leaves and redirects to the project list |
| `/projects/<id>/audit/` | Member | Events visible to the user, newest first. Columns: Time; Event, a short label such as `Status change` instead of the event code; Done by, the actor or `System`; Details, a sentence such as "moved Task #3 from Testing to Rework: «comment»" with links to the members and the task |

## Tasks

| URL | Access | Content and actions |
|---|---|---|
| `/projects/<id>/tasks/?filter=my` | Member | Task list. Filter tabs: My tasks (default), All, Draft pool, Development pool, Testing pool, Completed. Columns: name, status, priority, assignee, due date, since (`assigned_at`). Clicking a column header sorts by it and clicking again reverses the order; the sort is kept with the filter in the URL. Pool tabs show the release marker. Without a `filter` parameter, the tab last used for this project in this browser opens (see [Browser storage](../../architecture.md#browser-storage)). Create button with `task.create` |
| `/projects/<id>/tasks/new/` | `task.create` | POST creates a draft and redirects to its edit page |
| `/projects/<id>/tasks/<task_id>/` | Member | Fields, participants, the time the task has been with its assignee, in its pool, or completed (`assigned_at`), release marker, available action buttons, and status history from audit events. Transition, assign, and tester forms open in a modal dialog on this page that closes with Escape, Cancel, or a click outside it |
| `/projects/<id>/tasks/<task_id>/edit/` | `task.edit_any` or `task.edit_own` | Title, description, priority, due date; files of a draft ([Phase 2](../phase-2/pages.md#task-edit-page)) |
| `/projects/<id>/tasks/<task_id>/transition/<to_status>/` | Per [transition mapping](permissions.md#transition-to-permission) | POST performs the transition from the task page dialog. GET shows the same form as a page, also after a validation error: the comment pre-filled with the default text and, when relevant, developer, tester, or testing-pool choices; an unsent comment survives a page reload in the same tab ([Browser storage](../../architecture.md#browser-storage)) |
| `/projects/<id>/tasks/<task_id>/assign/` | `task.assign` | POST from the task page dialog; GET shows the form as a page. Select a participant with the required role or the pool |
| `/projects/<id>/tasks/<task_id>/tester/` | `task.assign` | POST from the task page dialog; GET shows the form as a page. Select or clear the advance tester |
| `/projects/<id>/tasks/<task_id>/claim/` | `task.claim_draft`, `task.claim_development`, or `task.claim_testing` for the task's pool | POST only; shown on pooled tasks |

Task URLs always include the project ID. The view loads the task through `project_tasks(user, project)`, so a task ID from another project returns 404.

The task page shows only the actions the user can perform. Default comment texts come from [Allowed transitions](../../roles-and-workflow.md#allowed-transitions).

## Error pages

With `DEBUG` off, errors are shown on site pages with the shared layout, a short explanation, and a link to the project list: 400 bad request, 403 access denied, 404 not found, 500 server error, and a failed CSRF check, shown as an expired form. The 500 and CSRF pages are rendered without the signed-in user, so their navigation has only the Projects link. Errors of a sent form or an action button are shown on its page in a dialog instead ([Error handling](../../architecture.md#error-handling), step 3.1).
