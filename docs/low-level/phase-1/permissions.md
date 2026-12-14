# Phase 1: Permissions

Permission codes and the `ROLE_PERMISSIONS` mapping in `projects/permissions.py`. Rules are defined in [Roles and task workflow](../../roles-and-workflow.md); enforcement is described in [Architecture](../../architecture.md#permission-enforcement).

## Baseline

Actions available to every active member are listed in [Role model](../../roles-and-workflow.md#role-model). They need only an active membership, not a permission code.

## Permission codes

| Code | Meaning |
|---|---|
| `project.edit_settings` | Edit project name and description |
| `project.manage_members` | Invite, revoke invitations, remove members |
| `project.manage_roles` | Assign and revoke roles |
| `project.view_full_audit` | View every project audit event |
| `task.create` | Create a draft |
| `task.edit_own` | Edit tasks created by the actor and drafts assigned to the actor |
| `task.edit_any` | Edit any task |
| `task.finalize_draft` | Draft → To do for a draft assigned to the actor |
| `task.assign` | Set or replace the assignee, send to a pool, set the advance tester |
| `task.claim_draft` | Claim from the draft pool |
| `task.claim_development` | Claim from the development pool |
| `task.claim_testing` | Claim from the testing pool |
| `task.work_development` | To do or Rework → In progress, In progress → Ready for testing, when the actor is the assignee |
| `task.submit_for_testing` | In progress → Ready for testing for any assignee |
| `task.work_testing` | Ready for testing → Testing in progress, Testing in progress → Production or Rework, when the actor is the assignee |
| `task.close` | Any active status or Production → Closed |
| `task.reopen_production` | Production → Rework |
| `task.reopen_closed` | Closed → Draft |

Ownership actions (transfer, close, reopen) check `project.owner == actor` and have no code.

## Role mapping

| Role | Codes |
|---|---|
| `project_admin` | `project.edit_settings`, `project.manage_members`, `project.manage_roles`, `project.view_full_audit` |
| `manager` | `task.edit_any`, `task.finalize_draft`, `task.claim_draft`, `task.assign`, `task.submit_for_testing`, `task.close`, `task.reopen_production`, `task.reopen_closed` |
| `task_creator` | `task.create`, `task.edit_own`, `task.finalize_draft`, `task.claim_draft`, `task.reopen_closed` |
| `developer` | `task.claim_development`, `task.work_development` |
| `tester` | `task.claim_testing`, `task.work_testing` |
| `observer` | — |

## Transition to permission

| Transition | Code | Contextual check |
|---|---|---|
| Draft → To do | `task.finalize_draft` | Actor is `assignee` |
| To do → In progress | `task.work_development` | Actor is `assignee` |
| In progress → Ready for testing | `task.work_development` or `task.submit_for_testing` | With `task.work_development` only, actor is `assignee` |
| Ready for testing → Testing in progress | `task.work_testing` | Actor is `assignee` |
| Testing in progress → Production | `task.work_testing` | Actor is `assignee` |
| Testing in progress → Rework | `task.work_testing` | Actor is `assignee` |
| Rework → In progress | `task.work_development` | Actor is `assignee` |
| Production → Rework | `task.reopen_production` | — |
| Production or active status → Closed | `task.close` | — |
| Closed → Draft | `task.reopen_closed` | — |

## Helpers

`projects/access.py`:

- `get_active_membership(user, project) -> ProjectMembership | None`.
- `get_permissions(membership) -> set[str]` combines the codes of all roles.
- `member_permissions(user, project) -> set[str]` returns the codes of the user's active membership, or an empty set for non-members.
- `require_permission(user, project, code) -> ProjectMembership` raises `PermissionDenied` when the membership is missing or lacks the code.
- `has_role(user, project, role) -> bool` checks that a user is an active member with a role; used to validate assigned developers and testers.
- `ensure_project_writable(project)` raises `ValidationError` when the project is closed.

`tasks/access.py` holds the contextual task checks shared by services and views: `can_edit_task(user, task, permissions)`; `claim_permission(task)`, which returns the code needed to claim a pooled task; `TRANSITIONS`, the table above as code; `can_transition(user, task, to_status, permissions)` and `available_transitions(user, task, permissions)`.
