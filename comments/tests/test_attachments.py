"""Task attachments and attachment removal (step 2.4)."""

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import InMemoryStorage, default_storage
from django.urls import reverse
from django.utils import timezone

from audit.models import AuditEvent
from comments.access import can_remove_attachments
from comments.models import TaskAttachment
from comments.selectors import task_attachments
from comments.services import add_comment, add_task_attachments, remove_attachment
from comments.tests.files import CONTENT, upload
from comments.tests.test_services import stored_files
from projects.access import member_permissions
from tasks.models import Task

Status = Task.Status
EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("name", ["owner", "dev", "tester", "manager", "admin", "observer"])
def test_every_active_member_can_attach_files_to_a_task(team, task_in, name):
    task = task_in(Status.TODO)
    actor = getattr(team, name)

    first, second = add_task_attachments(
        actor=actor, task=task, files=[upload("b.pdf"), upload("a.png")]
    )

    assert list(task.attachments.all()) == [first, second]
    assert (first.original_filename, first.mime_type) == ("b.pdf", "application/pdf")
    assert (second.size, second.uploader) == (len(CONTENT["png"]), actor)
    assert default_storage.open(first.storage_key).read() == CONTENT["pdf"]


def test_each_task_file_records_an_event(team, task_in):
    task = task_in(Status.TODO)

    attachment, _ = add_task_attachments(
        actor=team.dev, task=task, files=[upload("spec.pdf"), upload()]
    )

    events = AuditEvent.objects.filter(event_type=EventType.ATTACHMENT_ADDED).order_by("pk")
    assert events.count() == 2
    event = events.first()
    assert (event.project, event.task, event.actor) == (team.project, task, team.dev)
    assert (event.target_type, event.target_id) == ("comments.taskattachment", attachment.pk)
    assert event.changes == {
        "filename": "spec.pdf",
        "size": len(CONTENT["pdf"]),
        "mime_type": "application/pdf",
    }


@pytest.mark.parametrize("count", [0, 6])
def test_upload_needs_one_to_five_files(team, task_in, count):
    task = task_in(Status.TODO)

    with pytest.raises(ValidationError):
        add_task_attachments(actor=team.owner, task=task, files=[upload()] * count)
    assert stored_files(task) == []


def test_invalid_file_rejects_the_upload_before_storing(team, task_in):
    task = task_in(Status.TODO)

    with pytest.raises(ValidationError, match="setup.exe"):
        add_task_attachments(
            actor=team.owner, task=task, files=[upload(), upload("setup.exe", b"MZ")]
        )
    assert stored_files(task) == []


@pytest.mark.parametrize("error", [PermissionDenied, ValidationError])
def test_rejected_upload_deletes_stored_files(team, task_in, make_user, error):
    """A non-member or a Closed task is found under the lock, after the files are stored."""
    task = task_in(Status.CLOSED if error is ValidationError else Status.TODO)
    actor = team.owner if error is ValidationError else make_user("stranger")

    with pytest.raises(error):
        add_task_attachments(actor=actor, task=task, files=[upload(), upload("a.pdf")])
    assert stored_files(task) == []
    assert not TaskAttachment.objects.exists()


def test_closed_project_rejects_task_files(team, task_in):
    task = task_in(Status.TODO)
    team.project.closed_at = timezone.now()
    team.project.save()

    with pytest.raises(ValidationError):
        add_task_attachments(actor=team.owner, task=task, files=[upload()])


def test_storage_failure_removes_stored_task_files(team, task_in, monkeypatch):
    task = task_in(Status.TODO)
    real_save = InMemoryStorage.save

    def save_only_first(storage, name, content, **kwargs):
        if stored_files(task):
            raise OSError("Storage is not reachable")
        return real_save(storage, name, content, **kwargs)

    monkeypatch.setattr(InMemoryStorage, "save", save_only_first)

    with pytest.raises(ValidationError, match="Please try again"):
        add_task_attachments(actor=team.owner, task=task, files=[upload(), upload("a.pdf")])
    assert stored_files(task) == []


# Removal


@pytest.fixture
def task_file(team, task_in):
    return add_task_attachments(
        actor=team.dev, task=task_in(Status.TODO), files=[upload("spec.pdf")]
    )[0]


@pytest.fixture
def comment_file(team, task_in):
    comment = add_comment(
        actor=team.tester, task=task_in(Status.TODO), body="", files=[upload("shot.png")]
    )
    return comment.attachments.get()


def test_admin_removes_task_file_after_commit(team, task_file, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        remove_attachment(actor=team.admin, attachment=task_file)
        # The file stays until the transaction commits, so a rollback cannot lose it.
        assert default_storage.exists(task_file.storage_key)

    for callback in callbacks:
        callback()
    task_file.refresh_from_db()
    assert task_file.removed_by == team.admin
    assert task_file.is_removed
    assert not default_storage.exists(task_file.storage_key)


def test_removal_records_event_with_uploader(team, task_file, comment_file):
    remove_attachment(actor=team.admin, attachment=task_file)
    remove_attachment(actor=team.admin, attachment=comment_file)

    task_event, comment_event = AuditEvent.objects.filter(
        event_type=EventType.ATTACHMENT_REMOVED
    ).order_by("pk")
    assert (task_event.actor, task_event.affected_user) == (team.admin, team.dev)
    assert task_event.task == task_file.task
    assert (task_event.target_type, task_event.target_id) == (
        "comments.taskattachment",
        task_file.pk,
    )
    assert task_event.changes == {
        "filename": "spec.pdf",
        "size": len(CONTENT["pdf"]),
        "mime_type": "application/pdf",
    }
    assert comment_event.affected_user == team.tester
    assert comment_event.task == comment_file.comment.task
    assert comment_event.changes["comment_id"] == comment_file.comment_id


@pytest.mark.parametrize("name", ["dev", "tester", "manager", "creator", "observer"])
def test_only_project_admin_can_remove(team, task_file, name):
    with pytest.raises(PermissionDenied):
        remove_attachment(actor=getattr(team, name), attachment=task_file)
    task_file.refresh_from_db()
    assert not task_file.is_removed


def test_removed_file_cannot_be_removed_again(team, task_file):
    remove_attachment(actor=team.admin, attachment=task_file)

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=task_file)
    assert AuditEvent.objects.filter(event_type=EventType.ATTACHMENT_REMOVED).count() == 1


def test_stale_attachment_object_is_checked_under_the_lock(team, task_file):
    TaskAttachment.objects.filter(pk=task_file.pk).update(
        removed_at=timezone.now(), removed_by=team.admin
    )

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=task_file)


def test_closed_task_keeps_its_files(team, task_file):
    Task.objects.filter(pk=task_file.task_id).update(status=Status.CLOSED)

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=task_file)


def test_closed_project_keeps_its_files(team, comment_file):
    team.project.closed_at = timezone.now()
    team.project.save()

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=comment_file)


def test_failed_storage_deletion_does_not_fail_removal(
    team, task_file, monkeypatch, django_capture_on_commit_callbacks, caplog
):
    def fail(storage, name):
        raise OSError("Storage is not reachable")

    monkeypatch.setattr(InMemoryStorage, "delete", fail)

    with django_capture_on_commit_callbacks(execute=True):
        remove_attachment(actor=team.admin, attachment=task_file)

    task_file.refresh_from_db()
    assert task_file.is_removed
    assert task_file.storage_key in caplog.text


def test_can_remove_attachments(team, task_in):
    open_task = task_in(Status.TODO)
    admin = member_permissions(team.admin, team.project)

    assert can_remove_attachments(open_task, admin)
    assert not can_remove_attachments(open_task, member_permissions(team.manager, team.project))
    assert not can_remove_attachments(task_in(Status.CLOSED), admin)
    team.project.closed_at = timezone.now()
    assert not can_remove_attachments(open_task, admin)


# Pages


def detail_url(task):
    return reverse("task_detail", args=[task.project_id, task.pk])


def upload_url(task):
    return reverse("task_attachments", args=[task.project_id, task.pk])


def remove_url(attachment, task):
    return reverse("attachment_remove", args=[task.project_id, attachment.kind, attachment.pk])


def test_upload_adds_files_and_returns_to_the_section(client, team, task_in):
    task = task_in(Status.TODO)
    client.force_login(team.observer)

    response = client.post(upload_url(task), {"files": [upload("a.pdf"), upload("b.png")]})

    assert response.status_code == 302
    assert response.url == f"{detail_url(task)}#attachments"
    assert [a.original_filename for a in task.attachments.all()] == ["a.pdf", "b.png"]


def test_upload_error_is_a_message_on_the_task_page(client, team, task_in):
    task = task_in(Status.TODO)
    client.force_login(team.dev)

    response = client.post(upload_url(task), {"files": [upload("setup.exe", b"MZ")]}, follow=True)

    assert response.redirect_chain[-1][0] == f"{detail_url(task)}#attachments"
    assert "«setup.exe» has a file type that cannot be attached." in response.text
    assert not task.attachments.exists()


def test_upload_is_post_only_and_hidden_from_non_members(client, task_in, make_user, team):
    task = task_in(Status.TODO)
    client.force_login(make_user("stranger"))
    assert client.post(upload_url(task), {"files": [upload()]}).status_code == 404

    client.force_login(team.dev)
    assert client.get(upload_url(task)).status_code == 405


def test_task_page_lists_task_files(client, team, task_file):
    client.force_login(team.observer)

    html = client.get(detail_url(task_file.task)).text

    assert 'id="attachments"' in html
    open_url = reverse("attachment_open", args=[team.project.pk, "task", task_file.pk])
    assert f'href="{open_url}">spec.pdf</a>' in html
    assert upload_url(task_file.task) in html
    # Only project administrators see the Remove button.
    assert remove_url(task_file, task_file.task) not in html


def test_task_page_without_files(client, team, task_in):
    client.force_login(team.dev)

    assert "No attachments." in client.get(detail_url(task_in(Status.TODO))).text


def test_admin_sees_remove_on_task_and_comment_files(client, team, task_file, comment_file):
    client.force_login(team.admin)

    task_html = client.get(detail_url(task_file.task)).text
    comment_html = client.get(detail_url(comment_file.comment.task)).text

    assert remove_url(task_file, task_file.task) in task_html
    assert "Remove «spec.pdf»? The file will be deleted for good." in task_html
    assert remove_url(comment_file, comment_file.comment.task) in comment_html


def test_closed_task_has_no_upload_form_or_remove_button(client, team, task_file):
    Task.objects.filter(pk=task_file.task_id).update(status=Status.CLOSED)
    client.force_login(team.admin)

    html = client.get(detail_url(task_file.task)).text

    assert upload_url(task_file.task) not in html
    assert remove_url(task_file, task_file.task) not in html


def test_removed_file_has_no_remove_button(client, team, task_file):
    remove_attachment(actor=team.admin, attachment=task_file)
    client.force_login(team.admin)

    html = client.get(detail_url(task_file.task)).text

    assert "File removed by" in html
    assert remove_url(task_file, task_file.task) not in html


def test_admin_removes_task_file_and_returns_to_the_section(client, team, task_file):
    client.force_login(team.admin)

    response = client.post(remove_url(task_file, task_file.task))

    assert response.url == f"{detail_url(task_file.task)}#attachments"
    task_file.refresh_from_db()
    assert task_file.is_removed


def test_removing_comment_file_returns_to_the_comment(client, team, comment_file):
    client.force_login(team.admin)
    task = comment_file.comment.task

    response = client.post(remove_url(comment_file, task))

    assert response.url == f"{detail_url(task)}#comment-{comment_file.comment_id}"


def test_removing_twice_is_a_message(client, team, task_file):
    client.force_login(team.admin)
    client.post(remove_url(task_file, task_file.task))

    response = client.post(remove_url(task_file, task_file.task), follow=True)

    assert "This file has already been removed." in response.text


def test_remove_needs_the_permission(client, team, task_file, make_user):
    url = remove_url(task_file, task_file.task)
    client.force_login(team.manager)
    assert client.post(url).status_code == 403
    assert client.get(url).status_code == 405

    client.force_login(make_user("stranger"))
    assert client.post(url).status_code == 404


def test_task_file_opens_through_the_file_url(client, team, task_file, monkeypatch):
    monkeypatch.setattr("comments.views.attachment_url", lambda a: f"https://s3.test/{a.pk}")
    client.force_login(team.observer)
    url = reverse("attachment_open", args=[team.project.pk, "task", task_file.pk])

    assert client.get(url).url == f"https://s3.test/{task_file.pk}"
    remove_attachment(actor=team.admin, attachment=task_file)
    assert client.get(url).status_code == 404


def test_task_attachments_load_people_in_one_query(team, task_file, django_assert_num_queries):
    remove_attachment(actor=team.admin, attachment=task_file)

    with django_assert_num_queries(1):
        files = list(task_attachments(task_file.task))
        assert (files[0].uploader, files[0].removed_by) == (team.dev, team.admin)


def test_both_file_inputs_have_their_own_ids(client, team, task_in):
    """A label opens the first element with its for= id, so ids must not repeat."""
    client.force_login(team.dev)

    html = client.get(detail_url(task_in(Status.TODO))).text

    assert html.count('id="id_files"') == 1
    assert html.count('id="id_attachment_files"') == 1
