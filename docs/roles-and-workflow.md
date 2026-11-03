# Roles and Task Workflow

## Role model

Roles are assigned to a project membership. A user may hold multiple roles in the same project and different roles in other projects.

Accepting an invitation creates membership or reactivates a removed membership without roles. It cannot reactivate a frozen membership; that decision belongs to a project administrator.

Every active participant can open the project audit log. Project administrators see all events; other participants see all task-scoped events and events that affect their own membership, roles, invitations, or assignments.

Every active project member, including a member without assigned roles, can view all project tasks, add comments, and attach permitted files. Roles grant additional write and workflow permissions.

## Company owner

The company creator becomes its initial owner and company administrator. The owner can:

- invite and remove company employees;
- assign and revoke the company-administrator role;
- create company projects;
- select employees and assign their project roles during project creation;
- transfer ownership to another active company member;
- view the complete company audit log.

The owner must retain active company membership and the company-administrator role until ownership is transferred.

## Company administrator

A company administrator can:

- invite and remove company employees, except the owner;
- create company projects;
- select employees and assign their project roles during project creation;
- view the complete company audit log.

Company administrators cannot transfer ownership. Company roles do not grant access to company projects; every project still requires a separate project membership.

Removing an employee freezes their memberships in projects associated with the company. Frozen members lose project access immediately, while their project roles and assignments remain available for administrative review.

Company removal is rejected if the employee owns an affected project. The employee must transfer each project to another active project administrator first.

## Company employee

An employee appears in the company's employee directory and can be selected when a company project is created. Employees see only projects where they have an active project membership.

An active employee can view company audit events that directly affect their own membership, role, or invitation.

Users outside the company can still join a company project through the normal project invitation flow.

## Project owner

The project creator is its initial owner and project administrator. Ownership is not a separate role. Only the current owner can transfer ownership to another active project administrator. The owner must retain active membership and the project-administrator role until ownership is transferred.

## Project administrator

The project administrator can:

- edit project settings;
- invite and remove participants;
- reactivate or remove frozen participants;
- assign and revoke project roles;
- create, edit, assign, and close tasks;
- perform the status transitions explicitly allowed below;
- read and add comments;
- remove comment and task attachments;
- view all screenshots and task history;
- view the complete project audit log.

This role does not automatically grant Django system-administrator access.

Project roles are cumulative. A project administrator who works as an assignee must also hold the `developer` or `tester` role required by that workflow phase. Administrators may perform an allowed transition on behalf of the current assignee, but they cannot assign themselves as a developer or tester without the corresponding role.

## Manager

The manager can:

- edit task details;
- assign the current responsible participant;
- send tasks to the development pool;
- send tasks to the testing pool while moving them to Ready for testing;
- optionally select a tester;
- set priority and due date;
- reopen a Closed task to Draft;
- read and add comments;
- add screenshots and task files;
- perform the transitions explicitly allowed to managers in the workflow below.

Membership and role administration remains restricted to the project administrator.

Managers cannot reassign tasks blocked by a frozen membership; only a project administrator can resolve those assignments.

## Task creator

The task creator can:

- create tasks in `Draft`;
- edit the details of tasks they created, including after finalization;
- finalize their own draft by moving it to `To do` and, in the same operation, assigning an active developer or sending it to the development pool;
- reopen a task they created from `Closed` to `Draft`;
- read and add comments;
- add screenshots and task files.

This role does not grant general assignment or workflow-management permissions. After finalization, only a manager or project administrator can change the responsible participant.

## Developer

The developer can:

- view every task in the project;
- claim a task from the development pool;
- edit implementation details of assigned tasks;
- move an assigned task from To do or Rework to In progress;
- send an assigned task to Ready for testing;
- read and add comments;
- add screenshots and task files.

## Tester

The tester can:

- view every task in the project;
- claim a task from the testing pool;
- test assigned tasks;
- move an assigned task from Ready for testing to Testing in progress;
- move an assigned task from Testing in progress to Rework or Production;
- describe test results in comments;
- add screenshots and task files.

## Observer or client

The observer can:

- view every task in the project;
- view task history and screenshots;
- read and add comments;
- add screenshots and task files.

The observer cannot create, edit, assign, close, or change the status of tasks.

## Status definitions

### Draft

The creator is still defining the task. The task remains assigned to its creator until finalization.

### To do

The task has been finalized but development has not started. It is assigned to an active developer or available in the development pool.

### In progress

The assigned developer is actively working on the task.

### Ready for testing

The developer has completed the work. The task is assigned to its selected tester or available in the testing pool.

### Testing in progress

The assigned tester is actively verifying the task.

### Rework

Testing found issues that a developer must address.

### Production

Testing passed and the task is considered completed and delivered. It remains in Production until a manager or project administrator closes it.

### Closed

The task is archived after delivery or cancellation. Closing preserves its details, comments, screenshots, and history. The original task creator, a manager, or a project administrator can reopen it to `Draft` when the task becomes necessary again or was closed by mistake.

## Allowed transitions

- Draft to To do: the task creator who created the task, or a project administrator. The same operation must assign an active developer or send the task to the development pool.
- To do to In progress: assigned developer or project administrator. Claiming a pooled task assigns it but does not start it.
- In progress to Ready for testing: assigned developer, manager, or project administrator.
- Ready for testing to Testing in progress: assigned tester or project administrator. Claiming a pooled task assigns it but does not start testing.
- Testing in progress to Rework: assigned tester or project administrator.
- Testing in progress to Production: assigned tester or project administrator.
- Rework to In progress: assigned developer or project administrator. Claiming a pooled task assigns it but does not start it.
- Production to Rework: project administrator only, for an exceptional reopening.
- Production to Closed: manager or project administrator.
- Any open status other than Production to Closed: manager or project administrator.
- Closed to Draft: the original task creator, manager, or project administrator. The original creator must have active project membership. A custom non-empty reopening reason is required; `tester` is cleared and the original creator becomes `assignee`.

All other transitions are rejected. Every successful transition creates an immutable audit event containing the previous status, new status, user, time, and transition comment.

An `In progress` task must have an active developer as its assignee. A `Testing in progress` task must have the same active tester recorded as both tester and assignee. A manager or project administrator performing a transition on another user's behalf must still satisfy these invariants.

## Assignment rules

- A project can have any number of participants with developer and tester roles.
- A newly created `Draft` task is immediately assigned to its creator.
- Task title, description, tester, and due date may initially be empty.
- The creator finalizes their own draft by moving it to `To do` and assigning an active developer or sending it to the development pool in the same operation.
- A manager or project administrator can replace the responsible participant at any time in an unfinished workflow phase.
- `To do`, `In progress`, and `Rework` accept only active developers; `Ready for testing` and `Testing in progress` accept only active testers.
- `Draft` remains assigned to its creator, while `Production` and `Closed` remain unassigned.
- An active developer can claim a task from the development pool. Claiming changes the assignee but leaves the task in `To do` or `Rework` until the developer starts it.
- A tester may be selected in advance but is not required.
- Entering Ready for testing assigns the selected tester as the current assignee.
- If no tester is selected, or a manager or project administrator chooses the testing pool, entering Ready for testing clears both tester and assignee.
- An active tester can claim a task from the testing pool. Claiming sets both `tester` and `assignee` but leaves the task in `Ready for testing` until testing is started explicitly.
- Returning a task to Rework clears its assignee unless a manager or project administrator selects a developer immediately.
- Moving a task to Production or Closed clears its assignee and does not place it in a pool.
- Claiming or assigning a task updates its current assignee.
- Sending a task to a pool requires no assignment comment, but any simultaneous status transition still requires its normal transition comment.
- Assigned users must be active members of the same project.
- A user may be both developer and tester only if they hold both roles.
- A participant with active assignments cannot be removed until those assignments are changed.
- A frozen participant retains assignments, but affected tasks cannot progress until a project administrator reassigns them or reactivates the membership.
- The project owner cannot be frozen, removed, or lose the project-administrator role before ownership is transferred.

## Visibility rules

- Every active project member can view every task in the project.
- Frozen and removed members cannot access the project.
- The task list opens with the `My tasks` filter, containing active tasks where the current user is the assignee or selected tester.
- Active statuses are Draft, To do, In progress, Ready for testing, Testing in progress, and Rework.
- Users can switch to all tasks, either shared pool, or completed tasks.
- The completed-tasks filter contains Production and Closed tasks.
- Filters change only the displayed task list and do not grant or restrict access.
- Task comments, screenshots, attachments, and history are visible to every active project member.

## Status transition comments

Every status transition requires a comment. The transition form supplies a short default message appropriate to the target status. The user can edit this message before confirming the transition.

The transition from Testing in progress to Rework has no default text. The user performing the transition must provide a custom, non-empty description of the problem before it is accepted.

Reopening a task from Closed to Draft also requires a custom, non-empty reason.

The submitted comment is stored in the immutable status-change audit event. It is not duplicated as an editable normal comment.

Normal task comments are also immutable in the MVP. Participants can add comments and permitted attachments, but cannot edit, delete, or moderate comment text. Existing project-administrator rules for removing attachments remain unchanged.

## Closed companies and projects

The owner can close and reopen a company or project. Closing records the closure time and makes the entire scope read-only. A closed company also makes all associated projects read-only. Members retain read access according to their existing memberships, and membership states, roles, assignments, tasks, comments, and files remain unchanged.

No invitation, membership, role, settings, task, comment, or attachment change is allowed while the relevant company or project is closed. Reopening by the owner and the audit events for closing and reopening are the only permitted writes in the closed scope.

## Open policy decisions

The following details can be finalized during implementation without changing the core model:

- whether clients receive email notifications.
