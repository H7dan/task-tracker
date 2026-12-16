"""Comments against project closing and member removal at the same moment."""

import time

import pytest

from audit.models import AuditEvent
from comments import services
from comments.models import Comment
from projects import services as project_services
from projects.models import MembershipRole
from projects.tests.test_concurrency import run_together
from tasks.models import Task

pytestmark = pytest.mark.django_db(transaction=True)

EventType = AuditEvent.EventType


def race(monkeypatch, comment_call, project_call):
    """Comment first, then a project change while the comment waits between check and write.

    The pause in Comment.save is the widest window: the checks have passed, nothing is
    written yet. The project change starts a moment later, inside that window.
    """
    real_save = Comment.save

    def slow_save(self, *args, **kwargs):
        time.sleep(0.3)
        real_save(self, *args, **kwargs)

    monkeypatch.setattr(Comment, "save", slow_save)

    def delayed_project_call():
        time.sleep(0.1)
        return project_call()

    calls = iter([comment_call, delayed_project_call])
    run_together(lambda: next(calls)(), 2)


def events_in_commit_order():
    # With writes serialized by the project lock, insert order is commit order.
    return list(AuditEvent.objects.order_by("pk").values_list("event_type", flat=True))


@pytest.fixture
def scene(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("dev"), MembershipRole.Role.DEVELOPER)
    task = Task.objects.create(project=project, created_by=project.owner)
    return project, membership, task


def test_comment_during_project_closing_lands_before_it(scene, monkeypatch):
    project, membership, task = scene

    race(
        monkeypatch,
        lambda: services.add_comment(actor=membership.user, task=task, body="Hi"),
        lambda: project_services.close_project(actor=project.owner, project=project),
    )

    events = events_in_commit_order()
    assert EventType.PROJECT_CLOSED in events
    if EventType.COMMENT_CREATED in events:
        assert events.index(EventType.COMMENT_CREATED) < events.index(EventType.PROJECT_CLOSED)


def test_comment_during_removal_lands_before_it(scene, monkeypatch):
    project, membership, task = scene

    race(
        monkeypatch,
        lambda: services.add_comment(actor=membership.user, task=task, body="Hi"),
        lambda: project_services.remove_member(actor=project.owner, membership=membership),
    )

    events = events_in_commit_order()
    assert EventType.MEMBERSHIP_REMOVED in events
    if EventType.COMMENT_CREATED in events:
        assert events.index(EventType.COMMENT_CREATED) < events.index(EventType.MEMBERSHIP_REMOVED)
