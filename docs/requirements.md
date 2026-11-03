# Product Requirements

## Purpose

The application is a project-based task manager for managers, developers, testers, administrators, and clients. Access and permissions are assigned separately for each project.

## MVP scope

The first version must support:

- public account registration;
- user authentication and profile management;
- unique account codes and project invitations for registered users;
- optional company creation, membership, and ownership transfer;
- company invitations and an employee directory;
- project creation, ownership transfer, and membership management;
- multiple roles per user within one project;
- task creation, assignment, and status transitions;
- quick task creation with automatic defaults and a current assignee;
- development and testing pools with optional direct assignment;
- project-wide task visibility with a default personal filter;
- task comments with attachments and direct task attachments;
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
4. After acceptance, the system creates a project membership or reactivates one with `removed` status without roles. A frozen membership requires a project-administrator decision.
5. A project administrator assigns the required roles after the user joins.

Only one pending, unexpired invitation may exist for the same project and user. The same user may hold invitations to different projects and a company at the same time.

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

## Companies

Company membership is optional. A user can create a company only when they do not already have an active company membership. The creator becomes its owner and first company administrator.

A user may have at most one active company membership. Company owners and administrators can invite registered users by account code. A company invitation expires after 3 days, is restricted to the selected account, and is single-use. Only one pending, unexpired invitation may exist for the same company and user. A user may hold invitations from different companies; accepting one revokes the others in the same transaction. Acceptance fails if the invitee has already joined another company.

Company owners and administrators can:

- invite and remove employees;
- assign and revoke the company-administrator role;
- create projects associated with the company;
- select active company employees when creating a company project.

Only the current owner can transfer company ownership. The new owner must be an active company member and becomes a company administrator. The previous owner remains a company administrator unless that role is changed separately.

Company membership provides an employee directory but does not grant access to every company project. Project access continues to use explicit project memberships and project roles.

Removing an employee from a company automatically freezes their memberships in projects associated with that company. A frozen member immediately loses project access and cannot perform project actions, but their roles, assignments, and history remain unchanged until a project administrator decides what to do.

The project administrator can reactivate the frozen membership and keep the user as an external participant, or remove it after resolving active assignments. Tasks assigned to a frozen member remain visible but cannot progress until the administrator reactivates the member or reassigns the task.

If the employee owns a company project, company removal is rejected until the project is transferred manually to another active project administrator.

The company owner can close and reopen the company. A closed company remains readable but rejects every other data change in the company and all associated projects. Memberships, roles, assignments, tasks, comments, and files remain unchanged. Closing records its time; reopening clears it. Both operations are audited.

## Projects and membership

A user sees only projects where they have an active membership. Project membership can be active, frozen, or removed. A membership can contain multiple roles, but they grant permissions only while the membership is active.

An authenticated user can create a project. The creator becomes its initial owner, active member, and project administrator. The original creator remains recorded separately from the current owner.

A project can be personal or associated with the creator's company. Only the company owner or a company administrator can create a company project. During creation, they can select active company employees and assign project roles without searching by account code or sending separate project invitations.

Only selected employees receive project memberships. Other company employees cannot see the project. Users outside the company can still be invited through the normal project invitation flow.

The owner must remain an active project administrator. Only the current owner can transfer ownership, and the recipient must be another active project administrator. Removing or freezing the owner, or revoking that role, is rejected until ownership is transferred.

The project owner can close and reopen the project. A closed project remains readable to its active members but rejects every other project change. A project associated with a closed company is also read-only. Closing and reopening do not change memberships or task data and are both audited.

Project administrators can:

- invite and remove participants;
- reactivate or remove frozen participants;
- assign and revoke project roles;
- edit project settings;
- perform administrative task operations and the workflow transitions explicitly allowed for project administrators.

Project roles are cumulative. A project administrator who is also an assignee must hold the `developer` or `tester` role required by the current workflow phase.

System administration and project administration are separate concepts. A Django system administrator manages the whole installation; a project administrator manages only assigned projects.

## Tasks

Each task belongs to exactly one project and contains:

- optional title and description;
- current status;
- priority;
- user who created it;
- current assignee, or no assignee while the task is in a shared pool;
- optional assigned tester;
- optional due date;
- creation and update timestamps.

A task creator or project administrator can create a task without manually completing any task fields. The system immediately creates it with `Draft` status, `medium` priority, the current project and user, and the creator as its initial assignee. Until a title is added, the interface displays `Untitled task #<id>`.

The creator can edit the details of a task they created, including after finalization. To finalize a draft, the creator moves it to `To do` and, in the same operation, assigns an active developer or clears the assignee to send it to the shared development pool. Managers do not create tasks; they manage assignment after finalization. A manager or project administrator can assign an active developer directly or send the task to the pool. Any active project developer can claim a task from that pool, but claiming does not start work automatically. Tasks blocked by a frozen membership are an exception and can be reassigned only by a project administrator.

The tester is optional. The transition to `Ready for testing` assigns the selected tester as the current assignee. If no tester is selected, or a manager or project administrator explicitly chooses the testing pool, the transition clears both `tester` and `assignee`. Any active project tester can then claim the task, becoming both its tester and current assignee.

Unassigned tasks in `To do` or `Rework` form the development pool. Unassigned tasks in `Ready for testing` form the testing pool. Returning a task to `Rework` sends it to the development pool unless a manager or project administrator immediately selects a developer. `Production` and `Closed` tasks have no current assignee and do not appear in either pool.

Managers and project administrators may replace the responsible participant at any time in an unfinished workflow phase. Development phases require an active developer, and testing phases require an active tester. An assigned developer normally moves a `To do` task to `In progress` when work starts; a project administrator may perform the transition on the assignee's behalf. An `In progress` task must have an active developer as its assignee. A `Testing in progress` task must have an active tester recorded in both `tester` and `assignee`. Administrators cannot bypass these assignment invariants.

Sending a task to a shared pool does not require a separate comment. The assignment change is still audited. If pool entry happens together with a status transition, the normal transition comment remains required.

The initial statuses are:

1. Draft;
2. To do;
3. In progress;
4. Ready for testing;
5. Testing in progress;
6. Rework;
7. Production;
8. Closed.

Allowed transitions and role permissions are defined in [Roles and task workflow](roles-and-workflow.md).

Tasks are not physically deleted during normal project work. An unnecessary open task is moved to Closed.

Production records that testing passed and delivery completed. A manager or project administrator then moves the task to Closed for final archival.

The original task creator, a manager, or a project administrator can reopen a Closed task to Draft. Reopening requires a custom non-empty reason and an active project membership for the original creator, clears the tester, restores the original creator as assignee, and creates an audit event.

## Task visibility

- Every active project member can open every task in that project.
- The task page initially applies the `My tasks` filter.
- `My tasks` includes active tasks where the current user is the `assignee` or selected `tester`.
- Active task statuses are `Draft`, `To do`, `In progress`, `Ready for testing`, `Testing in progress`, and `Rework`.
- Users can switch to all project tasks, the development pool, the testing pool, or completed tasks.
- The completed-tasks filter contains `Production` and `Closed` tasks.
- Filters affect only the displayed list and never act as access-control boundaries.
- Comments, screenshots, attachments, and task history are available to every active project member.

## Comments and attachments

Every participant who can view a task can read and add comments on that task.

A comment contains:

- author;
- text;
- creation timestamp;
- up to 5 image or document attachments.

Comment attachments support the same image and document formats as direct task attachments. Each attachment is limited to 10 MB.

Comments cannot be edited, deleted, or moderated in the MVP. Editing and moderation are deferred.

Only project administrators can remove comment or task attachments. Removal deletes or invalidates the stored object according to the storage policy and always creates an audit event.

Changing a task status requires a transition comment. The form provides an editable default message, such as "Work started" or "Work completed." The final submitted text is stored in the immutable audit event for the transition.

Returning a task from Testing in progress to Rework is an exception: the user performing the transition must write a custom, non-empty description of the problem. No default comment is provided for this transition.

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

Antivirus scanning is not included in the MVP.

## Audit logs

Important actions are stored as append-only audit events:

- company creation and settings changes;
- company closing and reopening;
- company invitations, membership changes, administrator-role changes, and ownership transfer;
- project creation and settings changes;
- project closing and reopening;
- project ownership transfer;
- invitation creation, acceptance, and revocation;
- membership activation, freezing, reactivation, and removal;
- project role assignment and revocation;
- task creation and editing;
- task assignment and reassignment;
- task status changes, including the transition comment;
- comment creation;
- attachment addition and removal.

Each company has an audit log ordered by creation time. The company owner and administrators can view every company event. Other active employees can view events where they are the affected user.

Each project has a separate audit log. Active project administrators can view every project event. Other active members can view all task-scoped events and events where they are the affected user. Additional filters by event type, task, actor, or date may be added later without changing the data model.

Task status events form the task's history. Audit events must be recorded in the same transaction as the related change and implemented together with each operation.

Application runtime logs are operational data and are not exposed as user-facing audit logs.

## Security and access rules

- Every project, task, comment, and attachment query must be restricted by project membership.
- Frozen and removed project memberships grant no project access.
- Object identifiers alone must never grant access.
- Company and project invitations must expire after 3 days and be restricted to the selected account.
- A user cannot have duplicate pending invitations to the same company or project.
- Closed companies and projects are read-only except for reopening by their owner and the related audit write.
- Uploaded files must be validated against the format allowlist and the 10 MB per-file limit.
- Audit events must be immutable. The project log requires active membership; non-administrators receive task-scoped and personally relevant events.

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
- A company invitation expires after 3 days and cannot be accepted by another account.
- Accepting one company invitation revokes the user's other pending company invitations.
- A user cannot have duplicate pending invitations to the same company or project.
- A user can have no company or one active company membership.
- A company owner can transfer ownership only to an active employee.
- Company owners and administrators can select employees while creating a company project.
- Company employees cannot access projects where they have no project membership.
- Removing an employee freezes their company-project memberships until each project administrator reactivates or removes them.
- Company removal is rejected while the employee owns a company project.
- Tasks assigned to a frozen member are blocked until administrative resolution.
- A project creator becomes its owner and first project administrator.
- A project owner can transfer ownership only to another active project administrator.
- Company and project owners can close and reopen their scope; closed scopes remain readable but reject other changes.
- Accepting an invitation creates membership or reactivates a removed membership without assigning roles; it cannot bypass a frozen membership.
- A user can have different roles in different projects and multiple roles in one project.
- Users cannot access projects or tasks without active membership.
- Every active project member can access every task in the project.
- The task list opens with active `My tasks` based on `assignee` or `tester`, while Production and Closed tasks use a separate completed filter.
- A new task starts in `Draft` and is assigned to its creator.
- Finalizing a draft moves it to `To do` and assigns a developer or sends it to the development pool in one operation.
- Managers assign tasks but cannot create them.
- An assigned developer starts work by moving `To do` to `In progress`.
- Managers and project administrators can reassign unfinished tasks at any time while preserving phase-specific role requirements.
- Tasks follow the defined status workflow.
- Each task supports comments with up to 5 image or document attachments per comment and direct task attachments.
- Every individual screenshot or document is limited to 10 MB.
- Returning a task from Testing in progress to Rework requires a custom problem description.
- A Production task can be moved to Closed by a manager or project administrator.
- The original task creator, a manager, or a project administrator can reopen Closed to Draft with a reason.
- Tasks are closed instead of physically deleted.
- Normal comments are immutable in the MVP.
- Only project administrators can remove attachments.
- Important company and project changes appear in their respective audit logs according to the user's access.
- Permission and workflow rules have automated tests.
- PostgreSQL migrations can initialize an empty database.
