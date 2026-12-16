"""Readable audit log rows: a short label and a sentence for every Phase 1 event type."""

import pytest
from django.utils.html import strip_tags

from audit.descriptions import EVENT_LABELS, describe
from audit.models import AuditEvent
from projects.selectors import member_directory
from tasks.models import Task

EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


@pytest.fixture
def scene(make_project, make_user, add_member):
    """The owner (Member 1), Bob (#2), and Task #<id> with the title "Login"."""
    project = make_project()
    bob = make_user("bob", first_name="Bob")
    add_member(project, bob)
    task = Task.objects.create(project=project, created_by=project.owner, title="Login")
    return project, bob, task


def text(scene, event_type, changes=None, affected=True, task=False):
    project, bob, login = scene
    event = AuditEvent(
        event_type=event_type,
        project=project,
        actor=project.owner,
        affected_user=bob if affected else None,
        task=login if task else None,
        changes=changes or {},
    )
    return strip_tags(describe(event, member_directory(project)))


def test_every_event_type_has_a_label():
    assert set(EVENT_LABELS) == set(EventType)


@pytest.mark.parametrize(
    ("event_type", "changes", "affected", "task", "expected"),
    [
        (
            EventType.PROJECT_CREATED,
            {"name": "Apollo"},
            False,
            False,
            "created the project «Apollo»",
        ),
        (
            EventType.PROJECT_UPDATED,
            {"name": {"old": "A", "new": "B"}, "description": {"old": "", "new": "x"}},
            False,
            False,
            "renamed the project from «A» to «B» and changed the description",
        ),
        (EventType.PROJECT_CLOSED, {}, False, False, "closed the project"),
        (EventType.PROJECT_REOPENED, {}, False, False, "reopened the project"),
        (EventType.PROJECT_OWNERSHIP_TRANSFERRED, {}, True, False, "transferred ownership to Bob"),
        (EventType.INVITATION_CREATED, {}, True, False, "invited Bob"),
        (EventType.INVITATION_REVOKED, {}, True, False, "revoked the invitation of Bob"),
        (EventType.INVITATION_ACCEPTED, {}, True, False, "accepted the invitation"),
        (EventType.MEMBERSHIP_ACTIVATED, {"reactivated": False}, True, False, "joined the project"),
        (
            EventType.MEMBERSHIP_ACTIVATED,
            {"reactivated": True},
            True,
            False,
            "rejoined the project",
        ),
        (
            EventType.MEMBERSHIP_REMOVED,
            {"released_task_ids": [1, 2]},
            True,
            False,
            "removed Bob from the project (2 tasks released)",
        ),
        (EventType.MEMBERSHIP_LEFT, {"released_task_ids": []}, True, False, "left the project"),
        (
            EventType.ROLE_ASSIGNED,
            {"role": "developer"},
            True,
            False,
            "gave Bob the Developer role",
        ),
        (
            EventType.ROLE_REVOKED,
            {"role": "tester", "released_task_ids": [1]},
            True,
            False,
            "took the Tester role from Bob (1 task released)",
        ),
        (EventType.TASK_CREATED, {}, False, True, "created Login"),
        (
            EventType.TASK_UPDATED,
            {"title": {"old": "", "new": "Login"}, "priority": {"old": "medium", "new": "high"}},
            False,
            True,
            "edited Login: title, priority",
        ),
        (EventType.TASK_ASSIGNED, {"reason": "assign"}, True, True, "assigned Login to Bob"),
        (EventType.TASK_ASSIGNED, {"reason": "pool"}, True, True, "sent Login to the pool"),
        (EventType.TASK_ASSIGNED, {"reason": "claim"}, True, True, "claimed Login"),
        (
            EventType.TASK_ASSIGNED,
            {"reason": "release", "cause": "left"},
            True,
            True,
            "released Login from Bob (member left)",
        ),
        (
            EventType.TASK_ASSIGNED,
            {"reason": "release", "cause": "role_revoked", "field": "tester"},
            True,
            True,
            "removed Bob as tester of Login (role revoked)",
        ),
        (
            EventType.TASK_ASSIGNED,
            {"reason": "tester", "to_user_id": "BOB"},
            True,
            True,
            "made Bob the tester of Login",
        ),
        (
            EventType.TASK_ASSIGNED,
            {"reason": "tester", "to_user_id": None},
            True,
            True,
            "cleared the tester of Login",
        ),
        (
            EventType.TASK_STATUS_CHANGED,
            {"from_status": "testing", "to_status": "rework", "comment": "Button is broken"},
            False,
            True,
            "moved Login from Testing in progress to Rework: «Button is broken»",
        ),
        (EventType.COMMENT_CREATED, {"attachments": []}, False, True, "commented on Login"),
        (
            EventType.COMMENT_CREATED,
            {"attachments": ["a.png"]},
            False,
            True,
            "commented on Login with 1 file",
        ),
        (
            EventType.COMMENT_CREATED,
            {"attachments": ["a.png", "b.pdf"]},
            False,
            True,
            "commented on Login with 2 files",
        ),
        (
            EventType.ATTACHMENT_ADDED,
            {"filename": "spec.pdf", "size": 10, "mime_type": "application/pdf"},
            False,
            True,
            "attached «spec.pdf» to Login",
        ),
        (
            # The name stays in changes only, as on the task page.
            EventType.ATTACHMENT_REMOVED,
            {"filename": "spec.pdf", "size": 10, "mime_type": "application/pdf"},
            True,
            True,
            "removed a file uploaded by Bob from Login",
        ),
    ],
)
def test_event_sentence(scene, event_type, changes, affected, task, expected):
    if changes.get("to_user_id") == "BOB":
        changes = {**changes, "to_user_id": scene[1].pk}

    assert text(scene, event_type, changes, affected, task) == expected


def test_names_and_tasks_are_links(scene):
    project, bob, login = scene
    event = AuditEvent(
        event_type=EventType.TASK_ASSIGNED,
        project=project,
        actor=project.owner,
        affected_user=bob,
        task=login,
        changes={"reason": "assign"},
    )

    html = describe(event, member_directory(project))

    assert "data-member-card" in html
    assert f"/tasks/{login.pk}/" in html


def test_comment_is_escaped(scene):
    changes = {"from_status": "todo", "to_status": "in_progress", "comment": "<b>x</b>"}

    project, _, login = scene
    event = AuditEvent(
        event_type=EventType.TASK_STATUS_CHANGED,
        project=project,
        actor=project.owner,
        task=login,
        changes=changes,
    )

    assert "&lt;b&gt;" in describe(event, member_directory(project))
