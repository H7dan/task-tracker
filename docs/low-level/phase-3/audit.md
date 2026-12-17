# Phase 3: Code Inventory

A map of the code of Phases 1 to 3: URLs with their methods and checks, error handling, templates, scripts, styles, and stored data. Phase 3 added no models and no pages, so this file replaces the usual `models.md`, `services.md`, `pages.md`, and `permissions.md` ([Documentation guide](../../documentation-guide.md#low-level-phase-contents)). Like `pages.md`, it stays as a map after the phase: a step that changes one of these parts updates it.

The rules the code follows live in [Error handling](../../architecture.md#error-handling) and [Request handling](../../architecture.md#request-handling). The audit findings F1 to F21 were fixed in steps 3.1 to 3.5 and closed in step 3.6.

## Inventory

### URLs

Methods are the ones the view declares; every other method gets 405, and `config/test_urls.py` checks the methods, sign-in, and membership of every URL except Django Admin (step 3.4). Access follows the legend of [Phase 1 pages](../phase-1/pages.md). Every POST form carries a CSRF token. Views load the URL's project with `get_member_project()` and its task with `get_member_task()`, so a non-member gets 404.

| URL | View | Methods | Access check | Input |
|---|---|---|---|---|
| `/` | `RedirectView` to the project list | GET | User | — |
| `/admin/` | Django Admin | Django's | staff | Django's |
| `/accounts/register/` | `register` | GET, POST | Public | `RegistrationForm` |
| `/accounts/verify-email/<token>/` | `verify_email` | GET, POST | Public; the signed token | token checked by the service |
| `/accounts/login/` | `LoginView` | GET, POST | Public | Django's form; `next` checked by Django |
| `/accounts/logout/` | `LogoutView` | POST | Public | — |
| `/accounts/password-reset/` and its `done/`, `<uidb64>/<token>/`, `complete/` | Django's views | GET, POST for the forms, GET for `done/` and `complete/` | Public; the reset token | `VerifiedEmailPasswordResetForm`, Django's forms |
| `/accounts/password-change/` and `done/` | Django's views | GET, POST; GET for `done/` | User | Django's form |
| `/accounts/profile/` | `profile` | GET, POST | User | `ProfileForm` |
| `/accounts/profile/email/` | `profile_email` | POST | User | `EmailForm` |
| `/accounts/profile/email/resend/` | `profile_email_resend` | POST | User | — |
| `/invitations/` | `invitation_list` | GET | User | — |
| `/invitations/<id>/accept/` | `invitation_accept` | POST | User; the invitee's own invitation, others 404 | — |
| `/projects/` | `project_list` | GET | User | — |
| `/projects/new/` | `project_create` | GET, POST | User | `ProjectForm` |
| `/projects/<id>/` | `project_detail` | GET | Member | — |
| `/projects/<id>/settings/` | `project_settings` | GET, POST | `project.edit_settings`: view on GET, service on POST | `ProjectForm` |
| `/projects/<id>/close/`, `reopen/` | `project_close`, `project_reopen` | POST | Owner, in the service | — |
| `/projects/<id>/transfer/` | `project_transfer` | POST | Owner, in the service | `TransferForm` |
| `/projects/<id>/leave/` | `project_leave` | POST | Member who is not the owner, in the service | — |
| `/projects/<id>/members/` | `project_members` | GET | Member | — |
| `/projects/<id>/members/<number>/` | `member_card` | GET | Member | number looked up in the project |
| `/projects/<id>/members/<membership_id>/remove/` | `project_member_remove` | POST | `project.manage_members`, in the service; active membership of the project | — |
| `/projects/<id>/members/<membership_id>/roles/` | `project_member_roles` | POST | `project.manage_roles`, in the service; membership of the project | `RolesForm` |
| `/projects/<id>/invitations/` | `project_invite` | POST | `project.manage_members`, in the service | `InviteForm` |
| `/projects/<id>/invitations/<id>/revoke/` | `project_invitation_revoke` | POST | `project.manage_members`, in the service; invitation of the project | — |
| `/projects/<id>/tasks/` | `task_list` | GET | Member | `filter`, `sort` checked against fixed lists; `page` by the paginator |
| `/projects/<id>/tasks/new/` | `task_create` | POST | `task.create`, in the service | — |
| `/projects/<id>/tasks/<task_id>/` | `task_detail` | GET | Member; task of the project | — |
| `/projects/<id>/tasks/<task_id>/edit/` | `task_edit` | GET, POST | `can_edit_task`: view on GET, service on POST | `TaskForm`, `TaskAttachmentForm` |
| `/projects/<id>/tasks/<task_id>/claim/` | `task_claim` | POST | claim code of the task's pool, in the service | — |
| `/projects/<id>/tasks/<task_id>/transition/<to_status>/` | `task_transition` | GET, POST | 404 outside the transition table; `can_transition` in the view and the service | `TransitionForm` |
| `/projects/<id>/tasks/<task_id>/assign/`, `tester/` | `task_assign`, `task_tester` | GET, POST | `task.assign` in the view and the service | `AssignForm`, `TesterForm` |
| `/projects/<id>/tasks/<task_id>/comments/` | `comment_create` | GET, POST | Member; task of the project | `CommentForm` |
| `/projects/<id>/files/<kind>/<id>/` | `attachment_open` | GET | Member; file of a task of the project; `kind` checked | — |
| `/projects/<id>/files/<kind>/<id>/remove/` | `attachment_remove` | POST | `attachment.remove` or a draft's editor, in the service | — |
| `/projects/<id>/audit/` | `audit_log` | GET | Member; rows by [audit-log access](../../data-model.md#audit-log-access) | `page` by the paginator |

### Error handling

Done in step 3.1; see [Error handling](../../architecture.md#error-handling). Services raise `ValidationError` and `PermissionDenied`, membership-scoped querysets raise `Http404`; views pass `ValidationError` to `show_error()`, and `PostErrorMiddleware` turns `PermissionDenied` and `Http404` after POST into the error dialog (`config/errors.py`). Logging is `LOGGING` in `config/settings.py` with the filter in `config/log_filters.py`.

### Templates

- Layout: `templates/base.html` with navigation, theme toggle, email banner, the success message banner, the error dialog, the shared confirmation dialog, and the member card dialog.
- Page partials: `_pagination.html` in `templates/`, `projects/_project_header.html` (title and section tabs), `projects/_release_dialog.html`, `projects/_roles_dialog.html`, `tasks/_dialog.html`, `tasks/_status.html`, `tasks/_priority.html`, `tasks/_assignee.html`, `tasks/_release.html`, `comments/_attachment.html`, `comments/_comment_form.html`, `comments/_paperclip.html`.
- Shared form page: `form.html` in `templates/`, used by the password pages, project creation, and the assign and tester pages, and extended by `accounts/login.html`, `accounts/register.html`, and `accounts/password_reset_confirm.html`; `accounts/message.html` for one-line results.
- Template tag: `{% member user %}` in `projects/templatetags/members.py`.

### Scripts

Every script is a file in `static/js/`, loaded in `<head>` with `defer` except `theme.js`; page scripts come from `{% block scripts %}` after those of `base.html`. `config/test_templates.py` checks both in every template.

| Script | Loaded by | Depends on |
|---|---|---|
| `theme.js` | `base.html`, in `<head>` without `defer` | — |
| `countdown.js`, `dialogs.js`, `confirm.js`, `member-card.js` | `base.html` | `dialogs.js` and `confirm.js` need `countdown.js` |
| `file-limit.js`, `file-picker.js` | task, task edit, and comment form pages | `file-picker.js` after `file-limit.js` |
| `comment-form.js` | task and comment form pages | after `file-limit.js` |
| `transition-comment.js` | task and transition pages; sign-in and registration with `data-forget-all` | — |
| `task-filter.js` | task list | — |
| `password-hints.js` | registration | `json_script` value `min-password-length` |
| `copy.js` | profile | — |

### Styles

One stylesheet, `static/css/site.css`, with the light and dark palettes as custom properties. Components: buttons (`.button`, `.primary`), `.actions`, `.tabs`, `.project-nav`, dialogs (`dialog`, `.dialog-body`), tables, status and priority markers (`.status-<code>` and `.priority-<code>`, built from field values in templates), task overview, comments and the comment box, `.paperclip`, `.file-chips`, `.attachments`, `.messages`, `.banner`, `.back`, `.muted`, `.visually-hidden`. Every selector is used.

### Stored data

Reviewed in step 3.5. The browser keeps only the keys and cookies in [Browser storage](../../architecture.md#browser-storage); one-time messages wait in the session (`MESSAGE_STORAGE` in `config/settings.py`). Logs follow [Error handling](../../architecture.md#error-handling) (`config/log_filters.py`). Database fields match [Data model](../../data-model.md); audit event `changes` keep only values that the project's members can already see, never comment bodies or secrets. Django Admin: domain models are read-only; the user admin is Django's `UserAdmin` with the email, account code, and verification time read-only.

### Checked without findings

- No `|safe` or `mark_safe`; HTML built in Python uses `format_html`, which escapes its values.
- Only Django's `LoginView` reads `next`, and it accepts only URLs of this site.
- Every object in a URL is loaded through a membership-scoped queryset of the URL's project, or of the user for invitations.
- `verify_email` changes nothing on GET.
- List pages make as many database queries with many rows as with one (`config/test_queries.py`, step 3.6).
