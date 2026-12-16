# Roles and Task Workflow

This document is the single source of truth for roles, permissions, task fields editing, task statuses, transitions, assignment rules, member removal, task release, and task visibility. Other documents link here instead of repeating these rules.

## Role model

Roles are assigned to a project membership. A user may hold multiple roles in one project and different roles in other projects. Roles are cumulative and grant permissions only while the membership is `active`.

Project roles:

- `project_admin`;
- `manager`;
- `task_creator`;
- `developer`;
- `tester`;
- `observer`.

Every active member, including a member without roles, can:

- view every task in the project, its history, comments (Phase 2), and attachments (Phase 2);
- add comments and attach permitted files to them (Phase 2);
- view the project member list;
- view the project audit log within the limits defined in [Data model](data-model.md#auditevent);
- leave the project.

Roles grant additional permissions on top of this baseline.

The project creator receives `project_admin`, `manager`, and `task_creator` when the project is created. Accepting an invitation creates or reactivates a membership without roles; a project administrator assigns roles afterward.

## Project owner

Ownership is not a role; the current owner is recorded on the project. Only the owner can:

- transfer ownership to another active project administrator;
- close and reopen the project.

The owner must remain an active member with the `project_admin` role. The owner cannot be removed, frozen, leave the project, or lose `project_admin` until ownership is transferred.

## Project administrator

The project administrator manages the project, not its tasks. The administrator can:

- edit project settings;
- invite participants and revoke pending invitations;
- remove participants (see [Member removal and leaving](#member-removal-and-leaving));
- assign and revoke project roles, including their own;
- resolve frozen memberships: reactivate, remove, or reassign tasks blocked by a frozen member (Phase 3);
- remove comment and task attachments (Phase 2);
- view the complete project audit log.

Creating, editing, assigning, and moving tasks requires the corresponding task role. An administrator who needs these actions assigns the role to themselves. Project administration does not grant Django system-administrator access.

## Manager

The manager can:

- edit the details of any task (see [Task fields](#task-fields));
- assign or replace the responsible participant in an unfinished phase;
- send tasks to the development or testing pool;
- select or change the tester in advance;
- perform the transitions allowed to managers;
- claim drafts from the draft pool;
- reopen a Closed task to Draft.

The manager cannot create tasks, manage memberships or roles, or reassign tasks blocked by a frozen membership.

## Task creator

The task creator can:

- create tasks in `Draft`;
- edit the details of tasks they created and of drafts assigned to them;
- finalize drafts assigned to them;
- claim drafts from the draft pool;
- reopen a Closed task to Draft.

This role grants no assignment rights after finalization.

## Developer

The developer can:

- claim a task from the development pool;
- start and submit assigned tasks according to the workflow;
- report results in transition comments and normal comments.

Developers do not edit task fields.

## Tester

The tester can:

- claim a task from the testing pool;
- start testing assigned tasks and move them to `Production` or `Rework`;
- report results in transition comments and normal comments.

Testers do not edit task fields.

## Observer or client

The observer role grants nothing beyond the baseline. It makes a client's or stakeholder's participation explicit in the member list.

## Company roles (Phase 3)

Company membership is optional and limited to one active company per user.

The **company owner** can invite and remove employees, assign and revoke the company-administrator role, create company projects, select employees and assign their project roles during project creation, transfer ownership to another active employee, close and reopen the company, and view the complete company audit log. The owner must remain an active company administrator until ownership is transferred.

A **company administrator** can invite and remove employees except the owner, create company projects, select employees and their project roles during project creation, and view the complete company audit log.

A **company employee** appears in the employee directory and can be selected for company projects. An employee can view company audit events that affect them and can leave the company.

Company roles never grant project access. Every project still requires an explicit project membership.

Removing an employee from a company, or an employee leaving it, freezes their memberships in projects associated with that company. It is rejected while the employee owns such a project. Personal projects and projects of other companies are not affected.

A frozen member keeps roles and assignments but has no project access. Tasks where the frozen member is the `assignee` cannot change status until a project administrator reactivates the membership or reassigns the task. The administrator can also remove the frozen membership, which follows [Member removal and leaving](#member-removal-and-leaving).

## Task fields

| Field | Who can change it |
|---|---|
| `title`, `description`, `priority`, `due_date` | Task creator for tasks they created and drafts assigned to them; manager for any task |
| Task attachments (Phase 2) | Whoever can change `title` and `description`, only while the task is in `Draft`: they attach files to the task and remove its attachments. After finalization, files are attached to comments. Project administrators can also remove attachments |
| `tester` (advance selection) | Draft assignee during finalization; manager in an unfinished phase |
| `assignee`, `developer` | Only through assignment operations below |
| `status` | Only through transitions below |

`Closed` tasks are read-only until reopened: their fields cannot be edited, and comments and attachments cannot be added or removed (Phase 2). A task without a title is displayed as `Task #<id>`; titles are never required.

## Status definitions

- **Draft** — the task is being defined by its draft assignee.
- **To do** — finalized; assigned to a developer or waiting in the development pool.
- **In progress** — the assigned developer is working on it.
- **Ready for testing** — development is done; assigned to a tester or waiting in the testing pool.
- **Testing in progress** — the assigned tester is verifying it.
- **Rework** — testing found issues that a developer must fix.
- **Production** — testing passed and the work is delivered.
- **Closed** — archived after delivery or cancellation. Details, comments, files, and history are preserved.

Active statuses are `Draft`, `To do`, `In progress`, `Ready for testing`, `Testing in progress`, and `Rework`. Unfinished phases are the active statuses except `Draft`.

## Allowed transitions

Every transition requires a non-empty comment. The form pre-fills the default text where one exists; the user can edit it. Transitions without a default require custom text.

| Transition | Allowed actor | Default comment |
|---|---|---|
| Draft → To do | Draft assignee with `task_creator` or `manager` | Task is ready for work |
| To do → In progress | Assigned developer | Work started |
| In progress → Ready for testing | Assigned developer or manager | Work done. Where to check: |
| Ready for testing → Testing in progress | Assigned tester | Testing started |
| Testing in progress → Production | Assigned tester | Works as planned |
| Testing in progress → Rework | Assigned tester | — custom problem description required |
| Rework → In progress | Assigned developer | Rework started |
| Production → Rework | Manager | — custom reason required |
| Production → Closed | Manager | Task completed and archived |
| Any active status → Closed | Manager | Task cancelled |
| Closed → Draft | `task_creator` or `manager` | — custom reason required |

All other transitions are rejected. Every successful transition creates an immutable audit event with the previous status, new status, actor, time, and comment. The comment is stored only in that event and is not duplicated as a normal comment.

The developer's comment for `In progress → Ready for testing` should say what was done and where to check the result, such as a branch, pull request, build, or test environment. Screenshots and files go into normal comments.

## Assignment rules

A task has three participant fields:

- `developer` — the developer of the current work cycle;
- `tester` — the tester of the current work cycle;
- `assignee` — the participant who must act next.

`assignee` follows the phase:

| Status | `assignee` |
|---|---|
| Draft | The draft owner: creator, reopening user, or the user who claimed it; empty means draft pool |
| To do, In progress, Rework | Equals `developer`; empty means development pool |
| Ready for testing, Testing in progress | Equals `tester`; empty means testing pool |
| Production, Closed | Empty |

`In progress` and `Testing in progress` always require an assignee. Every assigned user must be an active member of the same project with the role the phase requires: `task_creator` or `manager` for `Draft`, `developer` for development phases, and `tester` for testing phases. A user holding both roles may be the `developer` and the `tester` of the same task, so a small team can test its own work.

`assigned_at` records when `assignee` last changed, including entering a pool. Task lists are sorted by it by default and show it as the time the task has been in its current place.

Operations:

- **Create.** The creator becomes `assignee`; `developer` and `tester` are empty.
- **Claim from the draft pool.** An active member with `task_creator` or `manager` becomes `assignee`. The task stays in `Draft`.
- **Finalize (Draft → To do).** The draft assignee selects an active developer, who becomes `developer` and `assignee`, or leaves both empty to use the development pool. A tester may be selected in advance.
- **Claim from the development pool.** An active developer becomes `developer` and `assignee`. The status does not change; starting work is a separate transition.
- **In progress → Ready for testing.** If a tester is selected and still active with the tester role, they become `assignee`. Otherwise `tester` and `assignee` are cleared and the task enters the testing pool. A manager may choose the testing pool explicitly, which also clears `tester`. `developer` is kept.
- **Claim from the testing pool.** An active tester becomes `tester` and `assignee`. Testing starts with a separate transition.
- **Testing in progress → Rework, or Production → Rework.** The task returns to its `developer` if they are still active with the developer role. Otherwise `developer` and `assignee` are cleared and the task enters the development pool. `tester` is kept, so the same tester receives the task again after rework.
- **To Production or Closed.** `assignee` is cleared. `developer` and `tester` are kept as a record of who did the work.
- **Closed → Draft.** The reopening user becomes `assignee`; `developer` and `tester` are cleared.
- **Manager reassignment.** In `To do`, `Rework`, and `Ready for testing`, a manager can select another participant with the required role or send the task to the pool. In `In progress` and `Testing in progress`, the manager can only replace the participant. Draft assignment changes only through [task release](#task-release) and claiming from the draft pool.

Sending a task to a pool and claiming it require no comment. Every assignment change is audited.

## Member removal and leaving

A project administrator removes a member through a confirmation dialog that lists the member's open tasks. Any active member except the owner can leave a project; every active project administrator with a verified email receives a notification.

Removal and leaving set the membership to `removed`, delete its role assignments, and [release](#task-release) the member's tasks in the same transaction.

## Task release

A task is released when its participant can no longer work on it: the member is removed, leaves, or loses a role the task needs (see the required roles in [Assignment rules](#assignment-rules)). Released work goes to a pool, so it is never stuck on someone who cannot act.

In the same transaction as the removal, leaving, or role revocation, each active task of the member changes as follows when the member no longer holds the required role:

| Situation | Result |
|---|---|
| `Draft` assigned to the member | Draft pool |
| `To do` or `Rework` assigned to the member | Development pool |
| `In progress` assigned to the member | Moved to `To do` in the development pool |
| `Ready for testing` assigned to the member | Testing pool |
| `Testing in progress` assigned to the member | Moved to `Ready for testing` in the testing pool |
| Member is `developer` or `tester` of another active task | The field is cleared |
| `Production` and `Closed` tasks | Unchanged |

Released status changes are recorded as status-change audit events with the comment `Released: member removed`, `Released: member left`, or `Released: role revoked`.

A released task is marked with the previous assignee and the reason on its page and in pool lists until someone claims it or is assigned to it.

## Task visibility

- Every active project member can view every task in the project.
- Frozen and removed members cannot access the project.
- The task list opens with the `My tasks` filter: active tasks where the user is the `assignee`, `developer`, or `tester`.
- Other filters: all tasks, draft pool, development pool, testing pool, and completed tasks.
- The draft pool contains unassigned `Draft` tasks. The development pool contains unassigned `To do` and `Rework` tasks. The testing pool contains unassigned `Ready for testing` tasks. Pools are queries, not separate storage.
- Every list is sorted by `assigned_at`, newest first, by default. The user can sort a list by any of its columns in either direction; priority sorts by importance and status by workflow order (Draft first, Closed last), not alphabetically; tasks without a title, due date, or assignee come last in both directions.
- Completed tasks are `Production` and `Closed`.
- Filters change only the displayed list and never grant or restrict access.

## Closed companies and projects

A closed project, or any project of a closed company (Phase 3), remains readable to its active members. Every other write is rejected: invitations, memberships, roles, settings, tasks, comments, and attachments. Only the owner's reopening and the audit events for closing and reopening are allowed. Closing changes no memberships, roles, assignments, tasks, comments, or files.
