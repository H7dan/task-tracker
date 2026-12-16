# Phase 2: Permissions

Additions to the [Phase 1 permissions](../phase-1/permissions.md). Rules are defined in [Roles and task workflow](../../roles-and-workflow.md).

## Baseline

Every active member can view comments and attachments, open files, add comments, and attach files to comments ([Role model](../../roles-and-workflow.md#role-model)). These actions need only an active membership, not a permission code.

## Permission codes

| Code | Meaning | Roles |
|---|---|---|
| `attachment.remove` | Remove a comment or task attachment | `project_admin` |

The code is added to `ROLE_PERMISSIONS` in `projects/permissions.py`.

## Contextual checks

Every write below also requires an open project (`ensure_project_writable`) and a task that is not `Closed` ([Task fields](../../roles-and-workflow.md#task-fields)).

| Action | Permission | Extra check |
|---|---|---|
| Add a comment | Active membership | — |
| Attach files to a task | `task.edit_any` or `task.edit_own`, as for editing the task ([Task fields](../../roles-and-workflow.md#task-fields)) | The task is in `Draft` |
| Remove an attachment | `attachment.remove`, or for a task attachment the right to attach files to the task | The attachment is not removed yet |
| Open a file | Active membership | The attachment is not removed; otherwise 404 |

Opening a file is a read, so it works in a closed project and on a `Closed` task.

`comments/access.py` holds `can_comment(task)`, true while the project is open and the task is not `Closed` (it covers attachments too), `can_remove_attachments(task, permissions)`, true with `attachment.remove` while `can_comment(task)` is true, and `can_change_task_files(user, task, permissions)`, true for the editors of a draft in an open project. They are shared by services and pages so a hidden button and a rejected request follow the same rule.
