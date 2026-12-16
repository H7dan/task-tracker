"""Readable audit log rows: a short label and a sentence instead of the event code.

The sentence continues the "Done by" column: "Bob" + "moved Task #3 to Testing".
"""

from django.urls import reverse
from django.utils.html import format_html, format_html_join

from projects.models import MembershipRole
from projects.templatetags.members import member_link
from tasks.models import Task
from tasks.selectors import RELEASE_CAUSES

from .models import AuditEvent

EventType = AuditEvent.EventType

EVENT_LABELS = {
    EventType.PROJECT_CREATED: "Project created",
    EventType.PROJECT_UPDATED: "Settings change",
    EventType.PROJECT_CLOSED: "Project closed",
    EventType.PROJECT_REOPENED: "Project reopened",
    EventType.PROJECT_OWNERSHIP_TRANSFERRED: "Ownership transfer",
    EventType.INVITATION_CREATED: "Invitation",
    EventType.INVITATION_REVOKED: "Invitation revoked",
    EventType.INVITATION_ACCEPTED: "Invitation accepted",
    EventType.MEMBERSHIP_ACTIVATED: "Member joined",
    EventType.MEMBERSHIP_REMOVED: "Member removed",
    EventType.MEMBERSHIP_LEFT: "Member left",
    EventType.ROLE_ASSIGNED: "Role change",
    EventType.ROLE_REVOKED: "Role change",
    EventType.TASK_CREATED: "Task created",
    EventType.TASK_UPDATED: "Task edited",
    EventType.TASK_ASSIGNED: "Assignment",
    EventType.TASK_STATUS_CHANGED: "Status change",
    EventType.COMMENT_CREATED: "Comment",
    EventType.ATTACHMENT_ADDED: "File added",
    EventType.ATTACHMENT_REMOVED: "File removed",
}


def _released(changes):
    """The " (2 tasks released)" suffix of a removal, leaving, or role revocation."""
    count = len(changes.get("released_task_ids", []))
    if not count:
        return ""
    return f" ({count} task{'s' if count > 1 else ''} released)"


def _project_update(changes):
    parts = []
    if "name" in changes:
        parts.append(
            format_html("renamed the project from «{}» to «{}»", *changes["name"].values())
        )
    if "description" in changes:
        parts.append("changed the description" if parts else "changed the project description")
    return format_html_join(" and ", "{}", ((part,) for part in parts))


def _assignment(event, user, task):
    changes = event.changes
    reason = changes["reason"]
    if reason == "assign":
        return format_html("assigned {} to {}", task, user)
    if reason == "pool":
        return format_html("sent {} to the pool", task)
    if reason == "claim":
        return format_html("claimed {}", task)
    if reason == "release":
        cause = RELEASE_CAUSES[changes["cause"]]
        if "field" in changes:
            return format_html("removed {} as {} of {} ({})", user, changes["field"], task, cause)
        return format_html("released {} from {} ({})", task, user, cause)
    # reason == "tester": affected_user is the new tester, or the previous one when cleared.
    if changes.get("to_user_id") is None:
        return format_html("cleared the tester of {}", task)
    return format_html("made {} the tester of {}", user, task)


def describe(event, members):
    """The sentence of an audit event as safe HTML, with links to members and the task.

    members comes from projects.selectors.member_directory(event.project).
    """
    changes = event.changes
    user = member_link(members, event.affected_user)
    task = ""
    if event.task_id:
        url = reverse("task_detail", args=[event.project_id, event.task_id])
        task = format_html('<a href="{}">{}</a>', url, event.task.display_name)
    match event.event_type:
        case EventType.PROJECT_CREATED:
            return format_html("created the project «{}»", changes["name"])
        case EventType.PROJECT_UPDATED:
            return _project_update(changes)
        case EventType.PROJECT_CLOSED:
            return "closed the project"
        case EventType.PROJECT_REOPENED:
            return "reopened the project"
        case EventType.PROJECT_OWNERSHIP_TRANSFERRED:
            return format_html("transferred ownership to {}", user)
        case EventType.INVITATION_CREATED:
            return format_html("invited {}", user)
        case EventType.INVITATION_REVOKED:
            return format_html("revoked the invitation of {}", user)
        case EventType.INVITATION_ACCEPTED:
            return "accepted the invitation"
        case EventType.MEMBERSHIP_ACTIVATED:
            return "rejoined the project" if changes.get("reactivated") else "joined the project"
        case EventType.MEMBERSHIP_REMOVED:
            return format_html("removed {} from the project{}", user, _released(changes))
        case EventType.MEMBERSHIP_LEFT:
            return format_html("left the project{}", _released(changes))
        case EventType.ROLE_ASSIGNED:
            role = MembershipRole.Role(changes["role"]).label
            return format_html("gave {} the {} role", user, role)
        case EventType.ROLE_REVOKED:
            role = MembershipRole.Role(changes["role"]).label
            return format_html("took the {} role from {}{}", role, user, _released(changes))
        case EventType.TASK_CREATED:
            return format_html("created {}", task)
        case EventType.TASK_UPDATED:
            return format_html("edited {}: {}", task, ", ".join(changes))
        case EventType.TASK_ASSIGNED:
            return _assignment(event, user, task)
        case EventType.TASK_STATUS_CHANGED:
            return format_html(
                "moved {} from {} to {}: «{}»",
                task,
                Task.Status(changes["from_status"]).label,
                Task.Status(changes["to_status"]).label,
                changes["comment"],
            )
        case EventType.COMMENT_CREATED:
            # The body is never in the log; only the number of attached files.
            count = len(changes.get("attachments", []))
            files = f" with {count} file{'s' if count > 1 else ''}" if count else ""
            return format_html("commented on {}{}", task, files)
        case EventType.ATTACHMENT_ADDED:
            return format_html("attached «{}» to {}", changes["filename"], task)
        case EventType.ATTACHMENT_REMOVED:
            # Like the task page, the sentence leaves out the name of the removed file.
            return format_html("removed a file uploaded by {} from {}", user, task)
    return event.event_type
