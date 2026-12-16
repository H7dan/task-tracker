"""What each fixed project role may do in general.

Contextual checks (status, creator, assignee) stay in services. Codes are described in
docs/low-level/phase-1/permissions.md.
"""

from .models import MembershipRole

Role = MembershipRole.Role

ROLE_PERMISSIONS: dict[str, set[str]] = {
    # The administrator manages the project, not its tasks.
    Role.PROJECT_ADMIN: {
        "project.edit_settings",
        "project.manage_members",
        "project.manage_roles",
        "project.view_full_audit",
        "attachment.remove",
    },
    Role.MANAGER: {
        "task.edit_any",
        "task.finalize_draft",
        "task.claim_draft",
        "task.assign",
        "task.submit_for_testing",
        "task.close",
        "task.reopen_production",
        "task.reopen_closed",
    },
    Role.TASK_CREATOR: {
        "task.create",
        "task.edit_own",
        "task.finalize_draft",
        "task.claim_draft",
        "task.reopen_closed",
    },
    Role.DEVELOPER: {"task.claim_development", "task.work_development"},
    Role.TESTER: {"task.claim_testing", "task.work_testing"},
    # Only the baseline every active member has.
    Role.OBSERVER: set(),
}
