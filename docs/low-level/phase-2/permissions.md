# Phase 2: Permissions

Additions to the [Phase 1 permissions](../phase-1/permissions.md). Rules are defined in [Roles and task workflow](../../roles-and-workflow.md).

## Baseline

Every active member can view comments and attachments, open files, add comments, and attach files to comments and directly to tasks ([Role model](../../roles-and-workflow.md#role-model)). These actions need only an active membership, not a permission code.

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
| Attach files to a task | Active membership | — |
| Remove an attachment | `attachment.remove` | The attachment is not removed yet |
| Open a file | Active membership | The attachment is not removed; otherwise 404 |

Opening a file is a read, so it works in a closed project and on a `Closed` task.

`comments/access.py` holds `can_comment(task)`, true while the project is open and the task is not `Closed` (it covers attachments too), and `can_remove_attachments(task, permissions)`, true with `attachment.remove` while `can_comment(task)` is true; it is shared by services and the task page so a hidden button and a rejected request follow the same rule.
