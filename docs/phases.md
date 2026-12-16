# Implementation Phases

The MVP is delivered in four phases. Each phase produces a working application and builds on the previous one without redesigning it.

## Phase 1: Core

Accounts, personal projects, and the complete task workflow.

- Registration with login and password, sign-in, profile, optional email with verification, and password reset.
- Account codes, project invitations, and the pending invitations page.
- Projects, ownership transfer, closing and reopening.
- Memberships, roles, member removal, leaving, and role revocation with task release.
- Tasks, assignment, pools, and every status transition.
- Task list filters.
- Audit events and the project audit log.

**Done when:** a team can run a task from draft to closure with every role, the permission and workflow tests pass, and migrations initialize an empty database.

Low-level documentation: [Phase 1](low-level/phase-1/).

### Phase 1 steps

Each step is small enough for one focused work session and ends with passing tests and lint checks, a [learning note](learning/en/README.md), [trimmed low-level documents](documentation-guide.md#lifecycle-of-low-level-documents) for the implemented parts, and a commit. Steps of later phases follow the same rule.

Two kinds of steps differ:

- **Documentation steps** (`N.0`) end with low-level documentation that meets the [definition of done](documentation-guide.md#definition-of-done), a refined step table for the phase, and a commit. They need no learning note.
- **Acceptance steps** close every phase. They check the phase's **Done when** criteria in the running application, review the phase's code, and decide or move to [Innovations](innovations/README.md) every open question of the phase that could wait. They end with a learning note and a commit like other steps.

Steps are started with the `/step` command in Claude Code (`.claude/commands/step.md`).

| Step | Scope |
|---|---|
| 1.1 | Project skeleton: settings, Docker Compose, test and lint setup, custom user model with account codes |
| 1.2 | Accounts: registration, sign-in, profile, email verification, password reset |
| 1.3 | Projects, memberships, roles, permission helpers, and audit event recording |
| 1.4 | Account-code lookup, project invitations, and the pending invitations page |
| 1.5 | Tasks: model, draft creation, field editing, and draft pool claiming. The task page shows fields, participants, and the edit and claim actions. The basic task list shows every project task with pagination, without filter tabs |
| 1.6 | Task lifecycle: status transitions with comments, finalization, assignment operations, development and testing pool claiming, manager reassignment, and the advance tester. The task page gets the transition, assign, and tester actions and the status history |
| 1.7 | Member removal, leaving, and role revocation with task release, which is the first way a draft enters the draft pool; the release marker on the task page; project closing, reopening, and ownership transfer |
| 1.8 | Task list filter tabs with the release marker in pool tabs, sorting by column, [browser storage](architecture.md#browser-storage) for the last task list filter, the audit log page, and the remaining workflow tests |
| 1.9 | Visual design: consistent layout and styles for every Phase 1 page on the shared stylesheet and theme palette, primary and secondary actions, task status and priority markers, narrow screens, and error pages; readable audit log rows, such as "Bob moved Task #3 to Testing", instead of event codes; [browser storage](architecture.md#browser-storage) for unsent transition comments; the theme key clash with Django Admin, which writes `auto` to the same `localStorage` key `theme`; shorter user names inside a project: every member gets a number in order of joining, kept on rejoining and never reused; a member without a name is shown as `Member N`, a named one by name; a click on a name opens a profile card with the name, project roles, joining date, and open task count. The account code is shown only in the user's own profile, because it is needed only to receive invitations; pending invitations show the project name and the inviter's name when they have one. This changes the display rule in [Requirements](requirements.md#users-and-accounts), which is updated first |
| 1.10 | Phase 1 acceptance |

## Phase 2: Comments and files

- Task comments.
- Comment and task attachments with upload validation.
- S3-compatible storage (MinIO in development) with presigned URLs.
- Attachment removal by project administrators.

**Done when:** members can discuss tasks and share files, non-members cannot get file URLs, and upload limits are tested.

### Phase 2 steps (preliminary)

Refined when the Phase 2 low-level documentation is written.

| Step | Scope |
|---|---|
| 2.0 | Low-level documentation for Phase 2; decide the files and storage open questions |
| 2.1 | MinIO in Docker Compose and `django-storages` settings |
| 2.2 | Comments: model, service, and comments on the task page |
| 2.3 | Comment and task attachments with upload validation |
| 2.4 | File access through presigned URLs, attachment removal, audit events, and upload limit tests |
| 2.5 | Phase 2 acceptance |

## Phase 3: Companies

- Companies, employee memberships, company invitations, and the employee directory.
- Company projects with selected employees.
- Employee removal and leaving with frozen project memberships, and their resolution by project administrators.
- Company ownership transfer, closing, and reopening.
- Company audit log.

**Done when:** company rules from [Roles and task workflow](roles-and-workflow.md#company-roles-phase-3) are covered by tests and Phase 1 projects keep working unchanged.

### Phase 3 steps (preliminary)

Refined when the Phase 3 low-level documentation is written.

| Step | Scope |
|---|---|
| 3.0 | Low-level documentation for Phase 3; decide the companies open questions |
| 3.1 | Companies, employee memberships, administrator roles, permission helpers, and audit events |
| 3.2 | Company invitations and the employee directory |
| 3.3 | Company projects with selected employees |
| 3.4 | Employee removal and leaving with frozen project memberships and their resolution |
| 3.5 | Company ownership transfer, closing and reopening, the company audit log, and Phase 1 regression tests |
| 3.6 | Phase 3 acceptance |

## Phase 4: Release preparation

- External security hardening listed in [Architecture](architecture.md#security-layers).
- Production email provider and sender domain.
- Production deployment: HTTPS, reverse proxy, environment configuration, and backups.

**Done when:** the application runs in production with real email and storage, and the hardening checklist is complete.

### Phase 4 steps (preliminary)

Refined before Phase 4 starts. Deployment tools are chosen in step 4.0.

| Step | Scope |
|---|---|
| 4.0 | Choose deployment tools and hosting; record the choices in [Architecture](architecture.md) |
| 4.1 | Hardening: sign-in and registration rate limiting, account-code lookup throttling, security headers, cookie settings, and dependency audit |
| 4.2 | Production email provider and sender domain with SPF and DKIM records |
| 4.3 | Deployment: production settings, reverse proxy, HTTPS, environment configuration, and backups |
| 4.4 | Phase 4 acceptance: run the hardening checklist and fix the findings |
