# Phase 4: Permissions

Phase 4 adds no permission codes. Rules are defined in [Roles and task workflow](../../roles-and-workflow.md#role-model) and [Email notifications](../../requirements.md#email-notifications-phase-4).

## Contextual checks

| Action | Permission | Extra check |
|---|---|---|
| Change one's own email preferences | Signed-in user | Only the user's own switches |
| Follow a task's comments | Active membership | `can_comment(task)`: the project is open and the task is not `Closed` |
| Stop following | Active membership | `can_comment(task)`, and the user is not the task's assignee |

Following is a write inside a project, so it follows the closed-project and closed-task rules of comments. `can_comment(task)` from [comments/access.py](../../../comments/access.py) is reused, so a hidden button and a rejected request follow the same rule.

## Recipients

Email recipients are not a permission: they are decided by the services in [Phase 4 services](services.md) from the table in [Email notifications](../../requirements.md#email-notifications-phase-4). Every recipient of a task email is an active member, because only active members can be an assignee or a follower.
