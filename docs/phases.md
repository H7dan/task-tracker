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

Each step is small enough for one focused work session and ends with passing tests and a commit.

| Step | Scope |
|---|---|
| 1.1 | Project skeleton: settings, Docker Compose, test and lint setup, custom user model with account codes |
| 1.2 | Accounts: registration, sign-in, profile, email verification, password reset |
| 1.3 | Projects, memberships, roles, permission helpers, and audit event recording |
| 1.4 | Project invitations and the pending invitations page |
| 1.5 | Tasks: drafts, field editing, status transitions, assignment, and pools |
| 1.6 | Member removal, leaving, and role revocation with task release; project closing, reopening, and ownership transfer |
| 1.7 | Task list filters, the audit log page, and the remaining workflow tests |

## Phase 2: Comments and files

- Task comments.
- Comment and task attachments with upload validation.
- S3-compatible storage (MinIO in development) with presigned URLs.
- Attachment removal by project administrators.

**Done when:** members can discuss tasks and share files, non-members cannot get file URLs, and upload limits are tested.

## Phase 3: Companies

- Companies, employee memberships, company invitations, and the employee directory.
- Company projects with selected employees.
- Employee removal and leaving with frozen project memberships, and their resolution by project administrators.
- Company ownership transfer, closing, and reopening.
- Company audit log.

**Done when:** company rules from [Roles and task workflow](roles-and-workflow.md#company-roles-phase-3) are covered by tests and Phase 1 projects keep working unchanged.

## Phase 4: Release preparation

- External security hardening listed in [Architecture](architecture.md#security-layers).
- Production email provider and sender domain.
- Production deployment: HTTPS, reverse proxy, environment configuration, and backups.

**Done when:** the application runs in production with real email and storage, and the hardening checklist is complete.
