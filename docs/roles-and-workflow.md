# Roles and Task Workflow

## Role model

Roles are assigned to a project membership. A user may hold multiple roles in the same project and different roles in other projects.

Accepting an invitation creates membership without roles. A project administrator assigns roles after the participant joins.

Every active participant can open the project audit log. Project administrators see all events; other participants see only events for tasks available to them and events that affect their own membership, roles, invitations, or assignments.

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
- view all screenshots and task history;
- view the complete project audit log.

This role does not automatically grant Django system-administrator access.

## Manager

The manager can:

- create tasks;
- edit task details;
- select the executor and tester;
- set priority and due date;
- read and add comments;
- add screenshots and task files;
- move tasks through valid transitions when management intervention is needed.

Membership and role administration remains restricted to the project administrator.

## Executor

The executor can:

- view only tasks where they are the assigned executor;
- edit implementation details of assigned tasks;
- move an assigned task from Task or Rework to In progress;
- send an assigned task to Ready for testing;
- read and add comments;
- add screenshots and task files.

## Tester

The tester can:

- view only tasks where they are the assigned tester;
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

The observer cannot create, edit, assign, delete, or change the status of tasks.

## Status definitions

### Task

The task has been created but work has not started.

### In progress

The executor is actively working on the task.

### Ready for testing

The executor has completed the work and it is waiting for the assigned tester to start verification.

### Testing in progress

The assigned tester is actively verifying the task.

### Rework

Testing found issues that the executor must address.

### Production

Testing passed and the task is considered completed and delivered.

### Closed

The task is no longer needed. Closing preserves its details, comments, screenshots, and history.

## Allowed transitions

- Task to In progress: assigned executor, manager, or project administrator.
- In progress to Ready for testing: assigned executor, manager, or project administrator.
- Ready for testing to Testing in progress: assigned tester or project administrator.
- Testing in progress to Rework: assigned tester or project administrator.
- Testing in progress to Production: assigned tester or project administrator.
- Rework to In progress: assigned executor, manager, or project administrator.
- Production to Rework: project administrator only, for an exceptional reopening.
- Any non-Production status to Closed: manager or project administrator.

All other transitions are rejected. Every successful transition creates an immutable audit event containing the previous status, new status, user, time, and transition comment.

## Assignment rules

- A project can have any number of participants with executor and tester roles.
- A manager selects one executor and one tester for each published task.
- A task can be saved as a draft without assignments.
- Publishing requires both assignments; there is no shared task pool.
- Assigned users must be active members of the same project.
- The executor must have the executor role.
- The tester must have the tester role.
- A user may be both executor and tester only if they hold both roles, though assigning different people is recommended.
- A participant with active assignments cannot be removed until those assignments are changed.
- The project owner cannot be removed or lose the project-administrator role before ownership is transferred.

## Visibility rules

- Project administrators, managers, and observers/clients see all project tasks.
- Executors see only tasks assigned to them as executor.
- Testers see only tasks assigned to them as tester.
- Users with multiple roles receive the union of their role permissions.
- Task comments, screenshots, and history are visible only to users who can view the task.

## Status transition comments

Every status transition requires a comment. The transition form supplies a short default message appropriate to the target status. The user can edit this message before confirming the transition.

The transition from Testing in progress to Rework has no default text. The tester must provide a custom, non-empty description of the problem before the transition is accepted.

The submitted comment is stored in the immutable status-change audit event. It is not duplicated as an editable normal comment.

## Open policy decisions

The following details can be finalized during implementation without changing the core model:

- whether clients receive email notifications;
- whether Closed tasks can be reopened and by which roles.
