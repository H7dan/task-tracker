# Phase 3: Audit Inventory

What the code of Phases 1 and 2 has, and what Phase 3 changes in it. Phase 3 adds no models and no pages, so this file replaces the usual `models.md`, `services.md`, `pages.md`, and `permissions.md` ([Documentation guide](../../documentation-guide.md#low-level-phase-contents)).

The rules the findings are fixed against live in [Error handling](../../architecture.md#error-handling) and [Request handling](../../architecture.md#request-handling). Each step deletes the findings it fixed and trims the inventory parts its code replaces; the acceptance step removes what is left or moves it to [Innovations](../../innovations/README.md).

## Inventory

### URLs

Methods are the ones the view accepts today; **any** means no method is declared. Access follows the legend of [Phase 1 pages](../phase-1/pages.md). Every POST form carries a CSRF token.

| URL | View | Methods | Access check | Input |
|---|---|---|---|---|
| `/` | `RedirectView` to the project list | any | none | — |
| `/admin/` | Django Admin | Django's | staff | Django's |
| `/accounts/register/` | `register` | GET, POST | Public | `RegistrationForm` |
| `/accounts/verify-email/<token>/` | `verify_email` | GET, POST | Public; the signed token | token checked by the service |
| `/accounts/login/` | `LoginView` | Django's | Public | Django's form; `next` checked by Django |
| `/accounts/logout/` | `LogoutView` | POST | — | — |
| `/accounts/password-reset/` and its `done/`, `<uidb64>/<token>/`, `complete/` | Django's views | Django's | Public; the reset token | `VerifiedEmailPasswordResetForm`, Django's forms |
| `/accounts/password-change/` and `done/` | Django's views | Django's | User | Django's form |
| `/accounts/profile/` | `profile` | GET, POST | User | `ProfileForm` |
| `/accounts/profile/email/` | `profile_email` | POST | User | `EmailForm` |
| `/accounts/profile/email/resend/` | `profile_email_resend` | POST | User | — |
| `/invitations/` | `invitation_list` | any | User | — |
| `/invitations/<id>/accept/` | `invitation_accept` | POST | User; the invitee's own invitation, others 404 | — |
| `/projects/` | `project_list` | any | User | — |
| `/projects/new/` | `project_create` | GET, POST | User | `ProjectForm` |
| `/projects/<id>/` | `project_detail` | any | Member | — |
| `/projects/<id>/settings/` | `project_settings` | GET, POST | `project.edit_settings`: view on GET, service on POST | `ProjectForm` |
| `/projects/<id>/close/`, `reopen/` | `project_close`, `project_reopen` | POST | Owner, in the service | — |
| `/projects/<id>/transfer/` | `project_transfer` | POST | Owner, in the service | `TransferForm` |
| `/projects/<id>/leave/` | `project_leave` | POST | Member who is not the owner, in the service | — |
| `/projects/<id>/members/` | `project_members` | any | Member | — |
| `/projects/<id>/members/<number>/` | `member_card` | any | Member | number looked up in the project |
| `/projects/<id>/members/<membership_id>/remove/` | `project_member_remove` | POST | `project.manage_members`, in the service; active membership of the project | — |
| `/projects/<id>/members/<membership_id>/roles/` | `project_member_roles` | POST | `project.manage_roles`, in the service; membership of the project | `RolesForm` |
| `/projects/<id>/invitations/` | `project_invite` | POST | `project.manage_members`, in the service | `InviteForm` |
| `/projects/<id>/invitations/<id>/revoke/` | `project_invitation_revoke` | POST | `project.manage_members`, in the service; invitation of the project | — |
| `/projects/<id>/tasks/` | `task_list` | any | Member | `filter`, `sort` checked against fixed lists; `page` by the paginator |
| `/projects/<id>/tasks/new/` | `task_create` | POST | `task.create`, in the service | — |
| `/projects/<id>/tasks/<task_id>/` | `task_detail` | any | Member; task of the project | — |
| `/projects/<id>/tasks/<task_id>/edit/` | `task_edit` | GET, POST | `can_edit_task`: view on GET, service on POST | `TaskForm`, `TaskAttachmentForm` |
| `/projects/<id>/tasks/<task_id>/claim/` | `task_claim` | POST | claim code of the task's pool, in the service | — |
| `/projects/<id>/tasks/<task_id>/transition/<to_status>/` | `task_transition` | GET, POST | 404 outside the transition table; `can_transition` in the view and the service | `TransitionForm` |
| `/projects/<id>/tasks/<task_id>/assign/`, `tester/` | `task_assign`, `task_tester` | GET, POST | `task.assign` in the view and the service | `AssignForm`, `TesterForm` |
| `/projects/<id>/tasks/<task_id>/comments/` | `comment_create` | GET, POST | Member; task of the project | `CommentForm` |
| `/projects/<id>/files/<kind>/<id>/` | `attachment_open` | GET | Member; file of a task of the project; `kind` checked | — |
| `/projects/<id>/files/<kind>/<id>/remove/` | `attachment_remove` | POST | `attachment.remove` or a draft's editor, in the service | — |
| `/projects/<id>/audit/` | `audit_log` | any | Member; rows by [audit-log access](../../data-model.md#audit-log-access) | `page` by the paginator |

### Error handling

- Services raise `ValidationError` for rule and state errors and `PermissionDenied` for missing permissions. Membership-scoped querysets raise `Http404`.
- Views catch `ValidationError` in 19 places in two shapes: `form.add_error(None, e)` on pages with a form (`register`, `profile_email`, `project_create`, `project_settings`, `task_edit`, `task_transition`, `_participant_form`, `comment_create`), and `messages.error(request, e.messages[0])` with a redirect after button actions (11 places).
- `PermissionDenied` and `Http404` are never caught: they render `templates/403.html` and `templates/404.html`, also after a POST.
- Error pages: 400, 403, 403 CSRF, 404, and 500 in `templates/`, tested in `config/tests.py`.
- Logging: only `comments/services.py` logs, with `logger.exception` on storage failures. There is no `LOGGING` setting.

### Templates

- Layout: `templates/base.html` with navigation, theme toggle, email banner, messages, the shared confirmation dialog, and the member card dialog.
- Page partials: `projects/_project_header.html` (title and section tabs), `projects/_release_dialog.html`, `projects/_roles_dialog.html`, `tasks/_dialog.html`, `tasks/_status.html`, `tasks/_priority.html`, `tasks/_assignee.html`, `comments/_attachment.html`, `comments/_comment_form.html`, `comments/_paperclip.html`.
- Shared form page: `accounts/form.html`, used by login, password pages, project creation, and the assign and tester pages; `accounts/message.html` for one-line results.
- Template tag: `{% member user %}` in `projects/templatetags/members.py`.

### Scripts

| Script | Loaded by | Depends on |
|---|---|---|
| `theme.js` | `base.html`, in `<head>` without `defer` | — |
| `countdown.js`, `confirm.js`, `member-card.js` | `base.html`, in `<head>` with `defer` | `confirm.js` needs `countdown.js` |
| `dialogs.js` | members and task pages, at the end of `<body>` | `countdown.js` |
| `file-limit.js`, `file-picker.js` | task, task edit, and comment form pages | `file-picker.js` after `file-limit.js` |
| `comment-form.js` | task and comment form pages | after `file-limit.js` |
| `transition-comment.js` | task and transition pages | — |
| `task-filter.js` | task list | — |
| inline `<script>` | `accounts/register.html` | — |
| inline `onclick` | `accounts/profile.html` (Copy button) | — |

### Styles

One stylesheet, `static/css/site.css`, with the light and dark palettes as custom properties. Components: buttons (`.button`, `.primary`), `.actions`, `.tabs`, `.project-nav`, dialogs (`dialog`, `.dialog-body`), tables, status and priority markers (`.status-<code>` and `.priority-<code>`, built from field values in templates), task overview, comments and the comment box, `.paperclip`, `.file-chips`, `.attachments`, `.messages`, `.banner`, `.back`, `.muted`, `.visually-hidden`. Every selector is used.

### Stored data

- Browser: the keys and cookies in [Browser storage](../../architecture.md#browser-storage). Flash messages in the `messages` cookie carry member and project names, such as "Bob has been removed."
- Database: see [Data model](../../data-model.md). Audit event `changes` keep project names and descriptions (old and new), task field values (old and new, including descriptions), status transition comments, file names, sizes, and types, invitation expiry, and user IDs. Comment bodies are never copied into events.
- Logs: storage failures with the original file name or the storage key.
- Django Admin: domain models are read-only; the user admin is Django's `UserAdmin`.

### Checked without findings

- No `|safe` or `mark_safe`; HTML built in Python uses `format_html`, which escapes its values.
- Only Django's `LoginView` reads `next`, and it accepts only URLs of this site.
- Every object in a URL is loaded through a membership-scoped queryset of the URL's project, or of the user for invitations.
- `verify_email` changes nothing on GET.

## Findings

### Step 3.1: error contract

- **F1. Unexpected errors are not logged.** Without a `LOGGING` setting and with `DEBUG` off, Django sends 500 tracebacks only to `mail_admins`, and `ADMINS` is empty. Add console logging as described in [Error handling](../../architecture.md#error-handling).
- **F2. Repeated error handling in views.** The 19 `except ValidationError` blocks move to one helper; the 11 `e.messages[0]` calls drop every message after the first one.
- **F3. Error messages are a banner.** By the user's decision, error messages open in a dialog over the page; success messages stay a banner.
- **F4. Errors of POST requests replace the page.** `PermissionDenied` and `Http404` after a button action or a form show the 403 and 404 pages; by the user's decision they return to the page with an error dialog. About 12 view tests that expect 403 or 404 after a POST change with this rule.

### Step 3.2: interface consistency

- **F5. Dialog code in three scripts.** Closing on Cancel and on a backdrop click is written in `dialogs.js`, `confirm.js`, and `member-card.js`; `dialogs.js` is loaded by two pages only. One dialog script in `base.html`, and one loading convention for all scripts.
- **F6. The shared form page lives in `accounts`.** `accounts/form.html` has branches for login and password reset only, and the assign, tester, and project creation pages built on it lack the back link and project name that the transition page has.
- **F7. Pagination markup** is repeated in `task_list.html` and `audit_log.html`.
- **F8. Date formats** `Y-m-d` and `Y-m-d H:i` are written in 13 places in templates.
- **F9. Inline scripts** in `register.html` and `profile.html` move to `static/js/`, so a strict Content-Security-Policy is possible in Phase 5.
- **F10. Small template repeats.** The task edit page submits with "Edit task" and has no back link; the release marker sentence is written in both the task list and the task page.

### Step 3.3: repeated logic

- **F11. Project and task loading** (`_get_project`, `_get_task`) is repeated in the views of `tasks`, `projects`, `comments`, and `audit`.
- **F12. The pool of each status** is written in five places: `tasks/_assignee.html`, `POOL_NAMES` in `projects/views.py`, `filter_tasks` and `FILTERS` in `tasks/selectors.py`, and `claim_permission` in `tasks/access.py`.
- **F13. Two ways to load permissions:** `member_permissions()` and `get_permissions(get_active_membership())` in `project_members` and `audit/selectors.py`.
- **F14. The status history query** is in `tasks/views.py` instead of a selector.
- **F15. Service error texts contradict [Requirements](../../requirements.md#users-and-accounts).** They show users through `User.__str__` ("Unnamed user") instead of the member label, and roles by code (`project_admin`) instead of their label: `tasks/services.py` (`_require_role`), `projects/services.py` (`assign_role`, `revoke_role`, `invite_member`).
- **F16. Sign-in leads to the profile.** `LOGIN_REDIRECT_URL` was set before projects existed; by the user's decision sign-in leads to the project list, registration still to the profile.

### Step 3.4: request contract

- **F17. Methods are not declared** by `project_list`, `project_detail`, `project_members`, `member_card`, `task_list`, `task_detail`, `audit_log`, `invitation_list`, and the `/` redirect, so they accept POST and other methods.
- **F18. No test covers every URL** for sign-in, membership, and allowed methods.
- **F19. Django Admin can change a user's email without its verification.** The email field is editable while `email_verified_at` is read-only, so a changed address stays verified and password reset can go to an address nobody confirmed.

### Step 3.5: data review

- **F20. Log records contain original file names**, which users choose and may contain personal data (`_store` in `comments/services.py`).
- **F21. Review of stored data:** audit event `changes`, flash message texts, `sessionStorage` comments, and log records against the rules in [Browser storage](../../architecture.md#browser-storage) and [Data model](../../data-model.md).
