# Innovations

Deferred features and postponed improvements, grouped by importance. Nothing here belongs to the current [phase plan](../phases.md).

When work on an item starts, decide its questions, write its rules into the owning document (see [Documentation guide](../documentation-guide.md)), add it to a phase, and delete it here.

## High

Needed soon after the core works.

- **Account deactivation.** Is deactivation performed only by a Django system administrator? What happens to the user's memberships, owned projects, and assigned tasks? An inactive user already receives no notifications ([Data model](../data-model.md#user)).
- **In-app notifications and invitation follow-ups.** Email notifications exist since [Phase 4](../requirements.md#email-notifications-phase-4).
  - Is an in-app notification center with read and unread states needed?
  - Should users receive a reminder before an invitation expires? It requires scheduled jobs.
  - Should project administrators see invitation delivery and viewing status?
  - Should a user be able to decline an invitation explicitly instead of letting it expire?

## Medium

- **Public launch.** Phase 5 packages the application as a Docker image that runs locally; running it on a public server was cut from Phase 5 and needs:
  - a rented Linux server with Docker, and a domain;
  - access from the internet: a Cloudflare Tunnel is the preferred option, so the server opens no ports and needs no certificates of its own; Django then reads the client address from `CF-Connecting-IP`, and storage gets a host of its own, such as `files.<domain>`, set in `S3_PUBLIC_URL`;
  - production settings: the domain in `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, HTTPS cookies, HSTS and other security headers, a content security policy, and no warnings from `manage.py check --deploy`;
  - rate limiting of sign-in and registration, throttling of account-code lookup and of the confirmation and password reset emails a user can request (today a user can send any number of confirmation emails to an address they entered); the counters must be shared by all application processes;
  - the outbox loop moved from the application container to a service of its own that stops gracefully, finishing the email it is sending, so a stop does not send it twice ([Email](../architecture.md#email)), and a scheduled `clearsessions`, which deletes expired sessions;
  - scheduled backups of the database and files with a tested restore;
  - a transactional email provider with a verified sender domain (SPF and DKIM records);
  - a deployment guide.
  - Does keeping interface preferences in browser storage ([Browser storage](../architecture.md#browser-storage)) need a consent notice under the ePrivacy rules?
- **Contacts and friend requests.** Project invitations use account codes until this exists.
  - How is a contact request accepted, rejected, blocked, or removed?
  - Can invitations be restricted to accepted contacts?
  - What profile information is visible before and after becoming contacts?
  - Are contact groups, aliases, or favorites needed?
- **Advanced task list filtering and sorting.** A rough idea, to be refined before work starts: pick the values to show in a column, such as only `Rework` and `Testing in progress` or only `high` priority, and sort within that selection. Is it combined with the filter tabs or a separate control? Is the selection kept in the URL and in [browser storage](../architecture.md#browser-storage)?
- **Direct messages between users**, started from the profile card of a project member (step 1.9). Who may write to whom, and are messages limited to shared projects? Are they delivered by email, in the application, or both? Related to contacts and real-time chat.
- **Reassignment reasons.** Should a manager's reassignment require a reason and email the previous assignee? Today only the new assignee is emailed ([Email notifications](../requirements.md#email-notifications-phase-4)).
- **Per-project task numbers** such as `PRJ-12` instead of the global `Task #<id>`.
- **Text formatting** in task descriptions and comments: bold, lists, links, and code. Today the text is shown as typed, with HTML tags as plain characters, and only line breaks are kept.
  - Markdown typed by hand, or a visual editor with buttons?
  - Which elements are allowed? Images and tables? Do links open in a new tab, and are only `http` and `https` addresses allowed?
  - The rendered HTML must pass an allowlist sanitizer, such as `nh3`, before it reaches a page, because [Request handling](../architecture.md#request-handling) forbids `|safe` and `mark_safe` for unchecked text. Where is the result kept: rendered on every view or stored next to the source text?
  - Is there a preview before saving?
  - How do formatted texts look in the plain-text and HTML emails of [Phase 4](../phases.md#phase-4-email-notifications)?
- **Password recovery without a verified email.** Today a Django system administrator sets a new password ([Requirements](../requirements.md#users-and-accounts)); is a self-service or project-administrator process needed?
- **Grace period for leaving** a project, such as 3 days, before access ends. Requires scheduled background jobs.
- **Client notifications.** Do clients need email notifications about task progress?
- **Combined emails.** Several emails about one task within a short time, such as a status change and a comment, combined into one. Requires holding emails back on a schedule; how long is the wait?
- **One-click unsubscribe.** A signed link in each notification that turns its switch off without signing in, and the `List-Unsubscribe` header that mail programs show as a button. Today the link opens the profile ([Email notifications](../requirements.md#email-notifications-phase-4)).
- **Company servers.** Companies were dropped from the MVP: a company is better served by its own server with a private task tracker than by shared hosting. If the idea returns, a company means a self-hosted installation for one organization. What does it need beyond today's projects: single sign-on, one administrator for all projects, an employee directory?
- **Subtasks and dependencies.**
- **Task boards and analytics.**
- **Custom roles and statuses.**
- **Antivirus scanning of uploads.** It would also cover macros in legacy DOC, XLS, and PPT files, which upload validation does not check ([File storage](../architecture.md#file-storage-phase-2)).
- **Dependency audit.** Regular checks of Python packages for known vulnerabilities, for example with `pip-audit`.
- **Project storage quota.** Is a limit on the total size of a project's files needed, and what happens when it is reached?

## Low

- **Claim and start in one action** for pooled tasks; today they are separate operations ([Assignment rules](../roles-and-workflow.md#assignment-rules)).
- **Assignment acknowledgement.** Should an assigned user explicitly accept or reject an assignment?
- **Image previews and automatic compression** for uploaded images.
- **Orphaned file cleanup.** A management command that deletes files in storage that no attachment references, left by a crash between upload and commit or by a failed deletion.
- **Account code regeneration.** Can users replace their account code, for example after sharing it too widely?
- **API integrations.**
- **Time tracking.**
- **Real-time chat.**
