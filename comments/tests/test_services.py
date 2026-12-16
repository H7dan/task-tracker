import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from audit.models import AuditEvent
from comments.access import can_comment
from comments.models import Comment
from comments.services import add_comment
from tasks.models import Task

Status = Task.Status

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("name", ["owner", "dev", "tester", "manager", "admin", "observer"])
def test_every_active_member_can_comment(team, task_in, name):
    task = task_in(Status.TODO)
    actor = getattr(team, name)

    comment = add_comment(actor=actor, task=task, body="Looks good")

    assert (comment.task, comment.author, comment.body) == (task, actor, "Looks good")


def test_comment_records_event_without_body(team, task_in):
    task = task_in(Status.IN_PROGRESS, assignee=team.dev, developer=team.dev)

    comment = add_comment(actor=team.dev, task=task, body="Secret detail")

    event = AuditEvent.objects.get(event_type=AuditEvent.EventType.COMMENT_CREATED)
    assert (event.project, event.task, event.actor) == (team.project, task, team.dev)
    assert (event.target_type, event.target_id) == ("comments.comment", comment.pk)
    assert event.changes == {"attachments": []}


def test_non_member_cannot_comment(team, task_in, make_user):
    with pytest.raises(PermissionDenied):
        add_comment(actor=make_user("stranger"), task=task_in(Status.TODO), body="Hi")
    assert not Comment.objects.exists()


def test_removed_member_cannot_comment(team, task_in):
    team.dev_membership.status = "removed"
    team.dev_membership.removed_at = timezone.now()
    team.dev_membership.save()

    with pytest.raises(PermissionDenied):
        add_comment(actor=team.dev, task=task_in(Status.TODO), body="Hi")


def test_closed_task_rejects_comments(team, task_in):
    with pytest.raises(ValidationError):
        add_comment(actor=team.owner, task=task_in(Status.CLOSED), body="Hi")
    assert not Comment.objects.exists()
    assert not AuditEvent.objects.filter(event_type="comment.created").exists()


def test_closed_project_rejects_comments(team, task_in):
    task = task_in(Status.TODO)
    team.project.closed_at = timezone.now()
    team.project.save()

    with pytest.raises(ValidationError):
        add_comment(actor=team.owner, task=task, body="Hi")


def test_stale_task_object_is_checked_under_the_lock(team, task_in):
    """The service reloads the task, so a closing that happened after loading still counts."""
    task = task_in(Status.TODO)
    Task.objects.filter(pk=task.pk).update(status=Status.CLOSED)

    with pytest.raises(ValidationError):
        add_comment(actor=team.owner, task=task, body="Hi")


@pytest.mark.parametrize("body", ["", "  \n\t "])
def test_empty_body_is_rejected(team, task_in, body):
    with pytest.raises(ValidationError):
        add_comment(actor=team.owner, task=task_in(Status.TODO), body=body)


def test_can_comment(team, task_in):
    assert can_comment(task_in(Status.PRODUCTION))
    assert not can_comment(task_in(Status.CLOSED))
    open_task = task_in(Status.TODO)
    team.project.closed_at = timezone.now()
    assert not can_comment(open_task)
