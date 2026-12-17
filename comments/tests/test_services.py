import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import InMemoryStorage, default_storage
from django.utils import timezone

from audit.models import AuditEvent
from comments.access import can_comment
from comments.models import Comment, CommentAttachment
from comments.services import add_comment
from comments.tests.files import CONTENT, upload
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


def stored_files(task):
    """Names of the task's files in storage."""
    try:
        return default_storage.listdir(f"projects/{task.project_id}/tasks/{task.pk}")[1]
    except FileNotFoundError:
        return []


def test_comment_files_are_stored_in_upload_order(team, task_in):
    task = task_in(Status.TODO)

    comment = add_comment(
        actor=team.dev, task=task, body="See files", files=[upload("b.pdf"), upload("a.png")]
    )

    first, second = comment.attachments.all()
    assert (first.original_filename, first.mime_type) == ("b.pdf", "application/pdf")
    assert (second.original_filename, second.size) == ("a.png", len(CONTENT["png"]))
    assert default_storage.open(first.storage_key).read() == CONTENT["pdf"]
    assert first.uploader == team.dev
    event = AuditEvent.objects.get(event_type=AuditEvent.EventType.COMMENT_CREATED)
    assert event.changes == {"attachments": ["b.pdf", "a.png"]}


def test_empty_body_is_allowed_with_files(team, task_in):
    comment = add_comment(actor=team.owner, task=task_in(Status.TODO), body=" ", files=[upload()])

    assert comment.attachments.count() == 1


def test_more_than_five_files_are_rejected(team, task_in):
    task = task_in(Status.TODO)

    with pytest.raises(ValidationError, match="5 files"):
        add_comment(actor=team.owner, task=task, body="Hi", files=[upload()] * 6)
    assert not Comment.objects.exists()
    assert stored_files(task) == []


def test_one_invalid_file_rejects_the_comment_before_storing(team, task_in):
    task = task_in(Status.TODO)

    with pytest.raises(ValidationError, match="setup.exe"):
        add_comment(
            actor=team.owner, task=task, body="Hi", files=[upload(), upload("setup.exe", b"MZ")]
        )
    assert not Comment.objects.exists()
    assert stored_files(task) == []


@pytest.mark.parametrize("error", [PermissionDenied, ValidationError])
def test_failed_check_deletes_uploaded_files(team, task_in, make_user, error):
    """Files are uploaded before the transaction, so a rejected comment must remove them."""
    task = task_in(Status.CLOSED if error is ValidationError else Status.TODO)
    actor = team.owner if error is ValidationError else make_user("stranger")

    with pytest.raises(error):
        add_comment(actor=actor, task=task, body="Hi", files=[upload(), upload("a.pdf")])
    assert stored_files(task) == []
    assert not CommentAttachment.objects.exists()


def test_storage_failure_removes_stored_files_and_asks_to_retry(team, task_in, monkeypatch):
    task = task_in(Status.TODO)
    real_save = InMemoryStorage.save

    def save_only_first(storage, name, content, **kwargs):
        if stored_files(task):
            raise OSError("Storage is not reachable")
        return real_save(storage, name, content, **kwargs)

    # Patched on the class: default_storage is a lazy proxy that tests rebuild.
    monkeypatch.setattr(InMemoryStorage, "save", save_only_first)

    with pytest.raises(ValidationError, match="The files could not be saved. Please try again."):
        add_comment(actor=team.owner, task=task, body="Hi", files=[upload(), upload("a.pdf")])
    assert stored_files(task) == []
    assert not Comment.objects.exists()


def test_storage_failure_log_names_the_key_not_the_file(team, task_in, monkeypatch, caplog):
    task = task_in(Status.TODO)

    def fail(storage, name, content, **kwargs):
        raise OSError("Storage is not reachable")

    monkeypatch.setattr(InMemoryStorage, "save", fail)

    with pytest.raises(ValidationError):
        add_comment(actor=team.owner, task=task, body="Hi", files=[upload("Alice Smith.pdf")])
    # File names are chosen by users and may carry personal data.
    assert "Alice Smith" not in caplog.text
    assert f"projects/{task.project_id}/tasks/{task.pk}/" in caplog.text
