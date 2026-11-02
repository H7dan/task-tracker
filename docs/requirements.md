# Product Requirements

## Purpose

The application is a project-based task manager for managers, executors, testers, administrators, and clients. Access and permissions are assigned separately for each project.

## MVP scope

The first version must support:

- public account registration;
- user authentication and profile management;
- unique account codes and project invitations for registered users;
- project creation and membership management;
- multiple roles per user within one project;
- task creation, assignment, and status transitions;
- one assigned executor and one assigned tester per published task, with no limit on project participants;
- role- and assignment-based task visibility;
- task comments, screenshots, and document attachments;
- a complete history of task status changes;
- project-level access isolation.

## User registration and profile

### Account registration

1. A user creates an account with a unique login and password.
2. The system stores only the password hash.
3. The system generates a unique, non-sequential account code in the form `XXXXX-XXXXX`.
4. The user signs in before accepting project invitations.

Email addresses, email verification, and email-based password recovery are deferred.

### Project invitation flow

1. A project administrator finds an existing account by its account code.
2. The system creates a project invitation linked to that account.
3. The invitation expires after 3 days and can be accepted only by the selected account.
4. After acceptance, the system creates or activates the project membership without roles.
5. A project administrator assigns the required roles after the user joins.

A mailbox or notification center for delivering invitations is deferred for later discussion. The MVP must still provide a minimal way for users to view pending project invitations.

### Stored user data

The user account contains:

- unique login used for authentication;
- unique account code used for project invitations;
- optional first and last name;
- password hash managed by Django;
- account status;
- creation and last-login timestamps.

Passwords are never stored or displayed in plain text. Authentication uses Django sessions, password hashing, and CSRF protection. The account code is a public identifier and must never be accepted as authentication.

Users can edit their own first name, last name, and password. Project roles are changed only by a project administrator.

## Projects and membership

A user sees only projects where they have an active membership. A membership can contain multiple roles.

An authenticated user can create a project. The creator becomes its initial owner, active member, and project administrator. The original creator remains recorded separately from the current owner so ownership transfer can be added later.

The owner must remain an active project administrator. Removing the owner or revoking that role requires ownership transfer, which is deferred beyond the MVP.

Project administrators can:

- invite and remove participants;
- assign and revoke project roles;
- edit project settings;
- perform all task operations within the project.

System administration and project administration are separate concepts. A Django system administrator manages the whole installation; a project administrator manages only assigned projects.

## Tasks

Each task belongs to exactly one project and contains:

- title and detailed description;
- current status;
- priority;
- user who created it;
- one assigned executor;
- one assigned tester;
- draft or published state;
- optional due date;
- creation and update timestamps.

A manager can save a draft without assignments. Publishing requires both an executor and a tester selected by the manager. There is no shared task pool.

The initial statuses are:

1. Task;
2. In progress;
3. Ready for testing;
4. Testing in progress;
5. Rework;
6. Production;
7. Closed.

Allowed transitions and role permissions are defined in [Roles and task workflow](roles-and-workflow.md).

Tasks are not physically deleted during normal project work. An unnecessary open task is moved to Closed.

## Task visibility

- Project administrators, managers, and observers/clients can see all project tasks.
- Executors can see only tasks where they are the assigned executor.
- Testers can see only tasks where they are the assigned tester.
- A user with several roles receives the combined visibility of those roles.
- Comments, screenshots, and task history follow the same visibility rules as their task.

## Comments and screenshots

Every participant who can view a task can read and add comments on that task.

A comment contains:

- author;
- text;
- creation and update timestamps;
- up to 5 screenshot attachments.

Comment attachments support JPEG, PNG, and WebP images. Each image is limited to 10 MB.

Comment authors can edit their own comments. Project administrators can moderate comments. Deleted comments should retain an audit record instead of being physically removed immediately.

Changing a task status requires a transition comment. The form provides an editable default message, such as "Work started" or "Work completed." The final submitted text is stored in the immutable audit event for the transition.

Returning a task to Rework is an exception: the tester must write a custom, non-empty description of the problem. No default comment is provided for this transition.

## Task files

Users who can edit or comment on a task can attach supporting documents and images directly to it.

The initial allowlist includes:

- JPEG and JPG;
- PNG;
- WebP;
- GIF;
- PDF;
- TXT;
- DOC and DOCX;
- XLS and XLSX;
- PPT and PPTX.

Executable files, scripts, macro-enabled Office files, archives, and unknown formats are rejected. File extension, MIME type, size, and detected content type must be validated.

Every attached file or screenshot is limited to 10 MB. There is no total project storage quota in the MVP.

## Audit logs

Important actions are stored as append-only audit events:

- project creation and settings changes;
- invitation creation, acceptance, and revocation;
- membership activation and removal;
- project role assignment and revocation;
- task creation, editing, and publication;
- task assignment and reassignment;
- task status changes, including the transition comment;
- comment creation, editing, and moderation;
- attachment addition and removal.

Each project has one audit log ordered by creation time. Active project administrators can view every event. Other active members can view events for tasks available to them and events where they are the affected user. Additional filters by event type, task, actor, or date may be added later without changing the data model.

Task status events form the task's history. Audit events must be recorded in the same transaction as the related change and implemented together with each operation.

Application runtime logs are operational data and are not exposed as user-facing audit logs.

## Security and access rules

- Every project, task, comment, and attachment query must be restricted by project membership.
- Object identifiers alone must never grant access.
- Project invitations must expire after 3 days and be restricted to the selected account.
- Uploaded files must be validated against the format allowlist and the 10 MB per-file limit.
- Audit events must be immutable. The project log requires active membership; non-administrators receive only task-visible or personally relevant events.

## Deferred features

The following features are useful but not required for the first implementation:

- email and in-app notification systems;
- account email and automated password recovery;
- Contacts and friend requests;
- subtasks and dependencies;
- time tracking;
- custom project roles and statuses;
- API integrations;
- real-time chat;
- task boards and analytics.

## MVP completion criteria

- A user can register an account and receive project invitations after signing in.
- A project invitation expires after 3 days and cannot be accepted by another account.
- A project creator becomes its owner and first project administrator.
- Accepting an invitation creates or activates membership without assigning roles.
- A user can have different roles in different projects and multiple roles in one project.
- Users cannot access projects or tasks without active membership.
- Executors and testers can access only tasks assigned to them.
- A published task always has one assigned executor and one assigned tester.
- Tasks follow the defined status workflow.
- Each task supports comments with up to 5 screenshots per comment and direct image or document attachments.
- Every individual screenshot or document is limited to 10 MB.
- Returning a task to Rework requires a custom problem description.
- Tasks are closed instead of physically deleted.
- Important project changes appear in the project audit log according to the user's access.
- Permission and workflow rules have automated tests.
- PostgreSQL migrations can initialize an empty database.
