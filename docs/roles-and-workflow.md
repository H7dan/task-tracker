# Roles and Task Workflow

## Role model

Roles are assigned to a project membership. A user may hold multiple roles in the same project and different roles in other projects.

Accepting an invitation creates membership without roles. A project administrator assigns roles after the participant joins.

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

Removing an employee from the company does not revoke project access automatically. A project administrator must deactivate that employee's membership in each project manually.

## Company employee

An employee appears in the company's employee directory and can be selected when a company project is created. Employees see only projects where they have an active project membership.

An active employee can view company audit events that directly affect their own membership, role, or invitation.

Users outside the company can still join a company project through the normal project invitation flow.

## Project owner

The project creator is its initial owner and project administrator. Ownership is not a separate role. The owner must retain active membership and the project-administrator role until ownership is transferred.

## Project administrator

The project administrator can:

- edit project settings;
- invite and remove participants;
- assign and revoke project roles;
- create, edit, assign, and close tasks;
- perform any valid status transition;
- read, add, and moderate comments;
- remove comment and task attachments;
- view all screenshots and task history;
- view the complete project audit log.

This role does not automatically grant Django system-administrator access.

## Manager

The manager can:

- create tasks;
- edit task details;
- assign the current responsible participant;
- send tasks to the development pool;
- send tasks to the testing pool while moving them to Ready for testing;
- optionally select a tester;
- set priority and due date;
- read and add comments;
- add screenshots and task files;
- perform the transitions explicitly allowed to managers in the workflow below.

Membership and role administration remains restricted to the project administrator.

## Developer

The developer can:

- view every task in the project;
- claim a task from the development pool;
- edit implementation details of assigned tasks;
- move an assigned task from Task or Rework to In progress;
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

### Task

The task has been created but work has not started.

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

The task is in its final archived state after delivery or cancellation. Closing preserves its details, comments, screenshots, and history.

## Allowed transitions

- Task to In progress: assigned developer, a developer claiming it from the pool, manager, or project administrator.
- In progress to Ready for testing: assigned developer, manager, or project administrator.
- Ready for testing to Testing in progress: assigned tester, a tester claiming it from the pool, or project administrator.
- Testing in progress to Rework: assigned tester or project administrator.
- Testing in progress to Production: assigned tester or project administrator.
- Rework to In progress: assigned developer, a developer claiming it from the pool, manager, or project administrator.
- Production to Rework: project administrator only, for an exceptional reopening.
- Production to Closed: manager or project administrator.
- Any open status other than Production to Closed: manager or project administrator.

All other transitions are rejected. Every successful transition creates an immutable audit event containing the previous status, new status, user, time, and transition comment.

An `In progress` task must have an active developer as its assignee. A `Testing in progress` task must have the same active tester recorded as both tester and assignee. A manager or project administrator performing a transition on another user's behalf must still satisfy these invariants.

## Assignment rules

- A project can have any number of participants with developer and tester roles.
- A newly created task is immediately assigned to its creator.
- Task title, description, tester, and due date may initially be empty.
- A manager or project administrator can assign an active developer or send the task to the development pool.
- An active developer can claim a task from the development pool.
- A tester may be selected in advance but is not required.
- Entering Ready for testing assigns the selected tester as the current assignee.
- If no tester is selected, or a manager or project administrator chooses the testing pool, entering Ready for testing clears both tester and assignee.
- An active tester can claim a task from the testing pool.
- Returning a task to Rework clears its assignee unless a manager or project administrator selects a developer immediately.
- Moving a task to Production or Closed clears its assignee and does not place it in a pool.
- Claiming or assigning a task updates its current assignee.
- Sending a task to a pool requires no assignment comment, but any simultaneous status transition still requires its normal transition comment.
- Assigned users must be active members of the same project.
- A user may be both developer and tester only if they hold both roles.
- A participant with active assignments cannot be removed until those assignments are changed.
- The project owner cannot be removed or lose the project-administrator role before ownership is transferred.

## Visibility rules

- Every active project member can view every task in the project.
- The task list opens with the `My tasks` filter, containing active tasks where the current user is the assignee or selected tester.
- Active statuses are Task, In progress, Ready for testing, Testing in progress, and Rework.
- Users can switch to all tasks, either shared pool, or completed tasks.
- The completed-tasks filter contains Production and Closed tasks.
- Filters change only the displayed task list and do not grant or restrict access.
- Task comments, screenshots, attachments, and history are visible to every active project member.

## Status transition comments

Every status transition requires a comment. The transition form supplies a short default message appropriate to the target status. The user can edit this message before confirming the transition.

The transition from Testing in progress to Rework has no default text. The user performing the transition must provide a custom, non-empty description of the problem before it is accepted.

The submitted comment is stored in the immutable status-change audit event. It is not duplicated as an editable normal comment.

## Open policy decisions

The following details can be finalized during implementation without changing the core model:

- whether clients receive email notifications;
- whether Closed tasks can be reopened and by which roles.
