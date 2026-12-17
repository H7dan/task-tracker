"""Task attachments and attachment removal (step 2.4); draft-only task files (step 2.5)."""

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import InMemoryStorage, default_storage
from django.urls import reverse
from django.utils import timezone

from audit.models import AuditEvent
from comments.access import can_change_task_files, can_remove_attachments
from comments.models import TaskAttachment
from comments.selectors import task_attachments
from comments.services import add_comment, add_task_attachments, remove_attachment
from comments.tests.files import CONTENT, upload
from comments.tests.test_services import stored_files
from config.errors import NOT_FOUND, PERMISSION_DENIED
from projects.access import member_permissions
from tasks.models import Task

Status = Task.Status
EventType = AuditEvent.EventType

pytestmark = pytest.mark.django_db


@pytest.fixture
def draft(team, task_in):
    """A draft created by and assigned to team.creator."""
    return task_in(Status.DRAFT, assignee=team.creator)


@pytest.mark.parametrize("name", ["creator", "manager"])
def test_draft_editors_attach_files(team, draft, name):
    task = draft
    actor = getattr(team, name)

    first, second = add_task_attachments(
        actor=actor, task=task, files=[upload("b.pdf"), upload("a.png")]
    )

    assert list(task.attachments.all()) == [first, second]
    assert (first.original_filename, first.mime_type) == ("b.pdf", "application/pdf")
    assert (second.size, second.uploader) == (len(CONTENT["png"]), actor)
    assert default_storage.open(first.storage_key).read() == CONTENT["pdf"]


@pytest.mark.parametrize("name", ["dev", "tester", "admin", "observer"])
def test_other_members_cannot_attach_files(team, draft, name):
    with pytest.raises(PermissionDenied):
        add_task_attachments(actor=getattr(team, name), task=draft, files=[upload()])
    assert stored_files(draft) == []


def test_files_are_attached_to_a_task_only_while_it_is_a_draft(team, task_in):
    """After finalization files go into comments, even for the task's creator."""
    task = task_in(Status.TODO)

    with pytest.raises(ValidationError, match="draft"):
        add_task_attachments(actor=team.creator, task=task, files=[upload()])
    assert stored_files(task) == []


def test_each_task_file_records_an_event(team, draft):
    task = draft

    attachment, _ = add_task_attachments(
        actor=team.creator, task=task, files=[upload("spec.pdf"), upload()]
    )

    events = AuditEvent.objects.filter(event_type=EventType.ATTACHMENT_ADDED).order_by("pk")
    assert events.count() == 2
    event = events.first()
    assert (event.project, event.task, event.actor) == (team.project, task, team.creator)
    assert (event.target_type, event.target_id) == ("comments.taskattachment", attachment.pk)
    assert event.changes == {
        "filename": "spec.pdf",
        "size": len(CONTENT["pdf"]),
        "mime_type": "application/pdf",
    }


@pytest.mark.parametrize("count", [0, 6])
def test_upload_needs_one_to_five_files(team, draft, count):
    task = draft

    with pytest.raises(ValidationError):
        add_task_attachments(actor=team.owner, task=task, files=[upload()] * count)
    assert stored_files(task) == []


def test_invalid_file_rejects_the_upload_before_storing(team, draft):
    task = draft

    with pytest.raises(ValidationError, match="setup.exe"):
        add_task_attachments(
            actor=team.owner, task=task, files=[upload(), upload("setup.exe", b"MZ")]
        )
    assert stored_files(task) == []


@pytest.mark.parametrize("error", [PermissionDenied, ValidationError])
def test_rejected_upload_deletes_stored_files(team, task_in, make_user, error):
    """A non-member or a Closed task is found under the lock, after the files are stored."""
    task = task_in(Status.CLOSED if error is ValidationError else Status.DRAFT)
    actor = team.owner if error is ValidationError else make_user("stranger")

    with pytest.raises(error):
        add_task_attachments(actor=actor, task=task, files=[upload(), upload("a.pdf")])
    assert stored_files(task) == []
    assert not TaskAttachment.objects.exists()


def test_closed_project_rejects_task_files(team, draft):
    task = draft
    team.project.closed_at = timezone.now()
    team.project.save()

    with pytest.raises(ValidationError):
        add_task_attachments(actor=team.owner, task=task, files=[upload()])


def test_fields_are_saved_with_the_files(team, draft):
    add_task_attachments(actor=team.creator, task=draft, files=[upload()], title="Spec")

    draft.refresh_from_db()
    assert (draft.title, draft.attachments.count()) == ("Spec", 1)


def test_rejected_fields_take_the_files_back(team, draft):
    """The edit page saves both at once, so an error there never leaves files attached."""
    too_long = "x" * (Task._meta.get_field("title").max_length + 1)

    with pytest.raises(ValidationError):
        add_task_attachments(actor=team.creator, task=draft, files=[upload()], title=too_long)
    assert not draft.attachments.exists()
    assert stored_files(draft) == []
    assert not AuditEvent.objects.filter(event_type=EventType.ATTACHMENT_ADDED).exists()


def test_storage_failure_removes_stored_task_files(team, draft, monkeypatch):
    task = draft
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
def task_file(team, draft):
    return add_task_attachments(actor=team.creator, task=draft, files=[upload("spec.pdf")])[0]


@pytest.fixture
def finalized_file(task_file):
    """A task file of a task finalized after the upload: its removal keeps the row."""
    Task.objects.filter(pk=task_file.task_id).update(status=Status.TODO, assignee=None)
    return task_file


@pytest.fixture
def comment_file(team, task_in):
    comment = add_comment(
        actor=team.tester, task=task_in(Status.TODO), body="", files=[upload("shot.png")]
    )
    return comment.attachments.get()


def test_admin_removes_finalized_file_after_commit(
    team, finalized_file, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        remove_attachment(actor=team.admin, attachment=finalized_file)
        # The file stays until the transaction commits, so a rollback cannot lose it.
        assert default_storage.exists(finalized_file.storage_key)

    for callback in callbacks:
        callback()
    finalized_file.refresh_from_db()
    assert finalized_file.removed_by == team.admin
    assert finalized_file.is_removed
    assert not default_storage.exists(finalized_file.storage_key)


def test_removal_records_event_with_uploader(team, task_file, comment_file):
    remove_attachment(actor=team.admin, attachment=task_file)
    remove_attachment(actor=team.admin, attachment=comment_file)

    task_event, comment_event = AuditEvent.objects.filter(
        event_type=EventType.ATTACHMENT_REMOVED
    ).order_by("pk")
    assert (task_event.actor, task_event.affected_user) == (team.admin, team.creator)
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


@pytest.mark.parametrize("name", ["creator", "manager"])
def test_draft_editors_remove_task_files(team, task_file, name):
    remove_attachment(actor=getattr(team, name), attachment=task_file)

    assert not TaskAttachment.objects.filter(pk=task_file.pk).exists()


def test_removal_from_a_draft_deletes_the_row_and_then_the_file(
    team, task_file, django_capture_on_commit_callbacks
):
    """A draft's file removal is a correction, so nothing is left to show on the page."""
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        remove_attachment(actor=team.creator, attachment=task_file)
        assert default_storage.exists(task_file.storage_key)

    for callback in callbacks:
        callback()
    assert not TaskAttachment.objects.filter(pk=task_file.pk).exists()
    assert not default_storage.exists(task_file.storage_key)
    # The audit event keeps what the row held.
    event = AuditEvent.objects.get(event_type=EventType.ATTACHMENT_REMOVED)
    assert (event.target_id, event.changes["filename"]) == (task_file.pk, "spec.pdf")


def test_file_deleted_by_another_request_is_already_removed(team, task_file):
    TaskAttachment.objects.filter(pk=task_file.pk).delete()

    with pytest.raises(ValidationError, match="already been removed"):
        remove_attachment(actor=team.creator, attachment=task_file)


@pytest.mark.parametrize("name", ["dev", "tester", "observer"])
def test_other_members_cannot_remove(team, task_file, name):
    with pytest.raises(PermissionDenied):
        remove_attachment(actor=getattr(team, name), attachment=task_file)
    task_file.refresh_from_db()
    assert not task_file.is_removed


def test_draft_editors_lose_removal_after_finalization(team, task_file):
    Task.objects.filter(pk=task_file.task_id).update(status=Status.TODO, assignee=None)

    with pytest.raises(PermissionDenied):
        remove_attachment(actor=team.creator, attachment=task_file)
    # Project administrators keep it.
    remove_attachment(actor=team.admin, attachment=task_file)


def test_draft_editors_cannot_remove_comment_files(team, draft):
    comment = add_comment(actor=team.dev, task=draft, body="", files=[upload("shot.png")])

    with pytest.raises(PermissionDenied):
        remove_attachment(actor=team.creator, attachment=comment.attachments.get())


def test_removed_file_cannot_be_removed_again(team, finalized_file):
    remove_attachment(actor=team.admin, attachment=finalized_file)

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=finalized_file)
    assert AuditEvent.objects.filter(event_type=EventType.ATTACHMENT_REMOVED).count() == 1


def test_stale_attachment_object_is_checked_under_the_lock(team, finalized_file):
    TaskAttachment.objects.filter(pk=finalized_file.pk).update(
        removed_at=timezone.now(), removed_by=team.admin
    )

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=finalized_file)


def test_closed_task_keeps_its_files(team, task_file):
    Task.objects.filter(pk=task_file.task_id).update(status=Status.CLOSED, assignee=None)

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=task_file)


def test_closed_project_keeps_its_files(team, comment_file):
    team.project.closed_at = timezone.now()
    team.project.save()

    with pytest.raises(ValidationError):
        remove_attachment(actor=team.admin, attachment=comment_file)


def test_failed_storage_deletion_does_not_fail_removal(
    team, finalized_file, monkeypatch, django_capture_on_commit_callbacks, caplog
):
    def fail(storage, name):
        raise OSError("Storage is not reachable")

    monkeypatch.setattr(InMemoryStorage, "delete", fail)

    with django_capture_on_commit_callbacks(execute=True):
        remove_attachment(actor=team.admin, attachment=finalized_file)

    finalized_file.refresh_from_db()
    assert finalized_file.is_removed
    assert finalized_file.storage_key in caplog.text


def test_can_remove_attachments(team, task_in):
    open_task = task_in(Status.TODO)
    admin = member_permissions(team.admin, team.project)

    assert can_remove_attachments(open_task, admin)
    assert not can_remove_attachments(open_task, member_permissions(team.manager, team.project))
    assert not can_remove_attachments(task_in(Status.CLOSED), admin)
    team.project.closed_at = timezone.now()
    assert not can_remove_attachments(open_task, admin)


def test_can_change_task_files(team, draft, task_in):
    def check(user, task):
        return can_change_task_files(user, task, member_permissions(user, team.project))

    assert check(team.creator, draft)
    assert check(team.manager, draft)
    assert not check(team.admin, draft)
    assert not check(team.creator, task_in(Status.TODO))
    team.project.closed_at = timezone.now()
    assert not check(team.creator, draft)


# Pages


def detail_url(task):
    return reverse("task_detail", args=[task.project_id, task.pk])


def edit_url(task):
    return reverse("task_edit", args=[task.project_id, task.pk])


def remove_url(attachment, task):
    return reverse("attachment_remove", args=[task.project_id, attachment.kind, attachment.pk])


def edit_data(**extra):
    return {"title": "Spec", "description": "", "priority": "medium", "due_date": "", **extra}


def test_edit_page_saves_fields_and_attaches_files(client, team, draft):
    client.force_login(team.creator)

    response = client.post(edit_url(draft), edit_data(files=[upload("a.pdf"), upload("b.png")]))

    assert response.url == detail_url(draft)
    draft.refresh_from_db()
    assert draft.title == "Spec"
    assert [a.original_filename for a in draft.attachments.all()] == ["a.pdf", "b.png"]


def test_invalid_file_on_edit_page_saves_nothing(client, team, draft):
    client.force_login(team.creator)

    response = client.post(edit_url(draft), edit_data(files=[upload("setup.exe", b"MZ")]))

    assert response.status_code == 200
    # The error opens in the dialog over the form, which keeps the typed values.
    dialog = response.text.split('<dialog id="error-dialog"')[1].split("</dialog>")[0]
    assert "«setup.exe» has a file type that cannot be attached." in dialog
    assert 'value="Spec"' in response.text
    draft.refresh_from_db()
    assert draft.title == ""
    assert not draft.attachments.exists()


def test_edit_page_has_a_file_input_only_for_a_draft(client, team, draft, task_in):
    client.force_login(team.creator)
    assert 'type="file"' in client.get(edit_url(draft)).text

    task = task_in(Status.TODO)
    assert 'type="file"' not in client.get(edit_url(task)).text
    # Files posted anyway are ignored: they are never read for a finalized task.
    client.post(edit_url(task), edit_data(files=[upload()]))
    assert not task.attachments.exists()


def test_task_page_lists_task_files(client, team, task_file):
    client.force_login(team.observer)

    html = client.get(detail_url(task_file.task)).text

    assert 'id="files"' in html
    open_url = reverse("attachment_open", args=[team.project.pk, "task", task_file.pk])
    assert f'href="{open_url}" target="_blank" rel="noopener">spec.pdf</a>' in html
    # Only project administrators and the draft's editors see the Remove button.
    assert remove_url(task_file, task_file.task) not in html


def test_task_page_without_files_has_no_files_list(client, team, draft):
    client.force_login(team.dev)

    assert 'id="files"' not in client.get(detail_url(draft)).text


def test_draft_editor_sees_remove_on_task_files_only(client, team, task_file):
    task = task_file.task
    comment = add_comment(actor=team.dev, task=task, body="", files=[upload("shot.png")])
    client.force_login(team.creator)

    html = client.get(detail_url(task)).text

    assert remove_url(task_file, task) in html
    assert remove_url(comment.attachments.get(), task) not in html


def test_admin_sees_remove_on_task_and_comment_files(client, team, task_file, comment_file):
    client.force_login(team.admin)

    task_html = client.get(detail_url(task_file.task)).text
    comment_html = client.get(detail_url(comment_file.comment.task)).text

    assert remove_url(task_file, task_file.task) in task_html
    assert "Remove «spec.pdf»? The file will be deleted for good." in task_html
    assert remove_url(comment_file, comment_file.comment.task) in comment_html


def test_closed_task_has_no_remove_button(client, team, task_file):
    Task.objects.filter(pk=task_file.task_id).update(status=Status.CLOSED, assignee=None)
    client.force_login(team.admin)

    html = client.get(detail_url(task_file.task)).text

    assert remove_url(task_file, task_file.task) not in html


def test_removed_file_has_no_remove_button(client, team, finalized_file):
    remove_attachment(actor=team.admin, attachment=finalized_file)
    client.force_login(team.admin)

    html = client.get(detail_url(finalized_file.task)).text

    assert "File removed by" in html
    assert remove_url(finalized_file, finalized_file.task) not in html


def test_admin_removes_finalized_file_and_returns_to_the_section(client, team, finalized_file):
    client.force_login(team.admin)

    response = client.post(remove_url(finalized_file, finalized_file.task))

    assert response.url == f"{detail_url(finalized_file.task)}#files"
    finalized_file.refresh_from_db()
    assert finalized_file.is_removed


def test_file_removed_from_a_draft_leaves_no_row_on_the_page(client, team, task_file):
    client.force_login(team.creator)

    response = client.post(remove_url(task_file, task_file.task), follow=True)

    assert "File removed." in response.text
    assert "File removed by" not in response.text


def test_removing_comment_file_returns_to_the_comment(client, team, comment_file):
    client.force_login(team.admin)
    task = comment_file.comment.task

    response = client.post(remove_url(comment_file, task))

    assert response.url == f"{detail_url(task)}#comment-{comment_file.comment_id}"


def test_removing_twice_is_a_message(client, team, finalized_file):
    client.force_login(team.admin)
    client.post(remove_url(finalized_file, finalized_file.task))

    response = client.post(remove_url(finalized_file, finalized_file.task), follow=True)

    assert "This file has already been removed." in response.text


def test_remove_needs_the_permission(client, team, task_file, post_error):
    url = remove_url(task_file, task_file.task)
    client.force_login(team.dev)

    assert post_error(client.post(url)) == (reverse("project_list"), [PERMISSION_DENIED])
    assert client.get(url).status_code == 405


def test_remove_by_a_non_member_is_not_found(client, task_file, make_user, post_error):
    client.force_login(make_user("stranger"))

    response = client.post(remove_url(task_file, task_file.task))

    assert post_error(response) == (reverse("project_list"), [NOT_FOUND])


def test_task_file_opens_through_the_file_url(client, team, task_file, monkeypatch):
    monkeypatch.setattr("comments.views.attachment_url", lambda a: f"https://s3.test/{a.pk}")
    client.force_login(team.observer)
    url = reverse("attachment_open", args=[team.project.pk, "task", task_file.pk])

    assert client.get(url).url == f"https://s3.test/{task_file.pk}"
    remove_attachment(actor=team.admin, attachment=task_file)
    assert client.get(url).status_code == 404


def test_task_attachments_load_people_in_one_query(team, finalized_file, django_assert_num_queries):
    remove_attachment(actor=team.admin, attachment=finalized_file)

    with django_assert_num_queries(1):
        files = list(task_attachments(finalized_file.task))
        assert (files[0].uploader, files[0].removed_by) == (team.creator, team.admin)
