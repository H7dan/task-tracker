import pytest
from django.urls import reverse
from django.utils import timezone

from comments.models import Comment, CommentAttachment
from comments.selectors import task_comments
from comments.services import add_comment
from comments.tests.files import upload
from config.errors import NOT_FOUND
from tasks.models import Task

Status = Task.Status

pytestmark = pytest.mark.django_db


@pytest.fixture
def task(team, task_in):
    return task_in(Status.TODO)


def comments_url(task):
    return reverse("comment_create", args=[task.project_id, task.pk])


def detail_url(task):
    return reverse("task_detail", args=[task.project_id, task.pk])


@pytest.mark.parametrize("method", ["get", "post"])
def test_non_member_gets_404(client, task, make_user, method, post_error):
    client.force_login(make_user("stranger"))

    response = getattr(client, method)(comments_url(task), {"body": "Hi"})

    if method == "post":
        assert post_error(response) == (reverse("project_list"), [NOT_FOUND])
    else:
        assert response.status_code == 404
    assert not Comment.objects.exists()


def test_task_of_another_project_is_not_found(client, team, task, make_project, post_error):
    other = make_project(owner=team.owner, name="Other")
    client.force_login(team.owner)

    response = client.post(reverse("comment_create", args=[other.pk, task.pk]), {"body": "Hi"})

    assert post_error(response) == (reverse("project_list"), [NOT_FOUND])


def test_post_adds_comment_and_redirects_to_it(client, team, task):
    client.force_login(team.observer)

    response = client.post(comments_url(task), {"body": "Where is the spec?"})

    comment = Comment.objects.get()
    assert (comment.author, comment.body) == (team.observer, "Where is the spec?")
    assert response.url == f"{detail_url(task)}#comment-{comment.pk}"


def test_empty_comment_shows_error_page(client, team, task):
    client.force_login(team.owner)

    response = client.post(comments_url(task), {"body": "   "})

    assert response.status_code == 200
    assert "A comment cannot be empty or contain only spaces." in response.text
    assert not Comment.objects.exists()


def test_too_long_comment_keeps_typed_text(client, team, task):
    client.force_login(team.owner)

    response = client.post(comments_url(task), {"body": "x" * 10_001})

    assert response.status_code == 200
    assert "x" * 10_001 in response.text
    # The form renders its fields by hand, so field errors must not get lost.
    assert "Ensure this value has at most 10000 characters" in response.text
    assert not Comment.objects.exists()


def test_task_page_shows_comments_oldest_first(client, team, task):
    add_comment(actor=team.dev, task=task, body="First\nline two")
    add_comment(actor=team.owner, task=task, body="<b>Second</b>")
    client.force_login(team.tester)

    html = client.get(detail_url(task)).text

    assert html.index("First<br>line two") < html.index("&lt;b&gt;Second&lt;/b&gt;")
    assert f'action="{comments_url(task)}"' in html
    assert "No comments yet." not in html


def test_task_page_without_comments(client, team, task):
    client.force_login(team.owner)

    assert "No comments yet." in client.get(detail_url(task)).text


def test_closed_task_shows_note_instead_of_form(client, team, task_in):
    task = task_in(Status.CLOSED)
    client.force_login(team.owner)

    html = client.get(detail_url(task)).text

    assert "The task is closed." in html
    assert f'action="{comments_url(task)}"' not in html


def test_closed_project_shows_note_and_rejects_post(client, team, task):
    team.project.closed_at = timezone.now()
    team.project.save()
    client.force_login(team.owner)

    assert "The project is closed." in client.get(detail_url(task)).text
    response = client.post(comments_url(task), {"body": "Hi"})
    assert response.status_code == 200
    assert not Comment.objects.exists()


def test_task_comments_load_authors_and_files_in_two_queries(team, task, django_assert_num_queries):
    for name in ["owner", "dev", "tester"]:
        add_comment(actor=getattr(team, name), task=task, body="Hi", files=[upload()])

    with django_assert_num_queries(2):
        comments = list(task_comments(task))
        assert [c.author.username for c in comments] == ["owner", "dev", "tester"]
        assert [a.uploader.username for c in comments for a in c.attachments.all()] == [
            "owner",
            "dev",
            "tester",
        ]


def test_post_with_files_adds_attachments(client, team, task):
    client.force_login(team.dev)

    response = client.post(comments_url(task), {"body": "", "files": [upload(), upload("a.pdf")]})

    comment = Comment.objects.get()
    assert response.url == f"{detail_url(task)}#comment-{comment.pk}"
    assert [a.original_filename for a in comment.attachments.all()] == ["photo.png", "a.pdf"]


def test_invalid_file_shows_error_page_with_typed_text(client, team, task):
    client.force_login(team.owner)

    response = client.post(
        comments_url(task), {"body": "My typed text", "files": [upload("setup.exe", b"MZ")]}
    )

    assert response.status_code == 200
    assert "«setup.exe» has a file type that cannot be attached." in response.text
    assert "My typed text" in response.text
    assert not Comment.objects.exists()


def test_form_lists_allowed_formats_and_limits(client, team, task):
    client.force_login(team.owner)

    html = client.get(detail_url(task)).text

    assert 'enctype="multipart/form-data"' in html
    assert "Up to 5 files, 10 MB each: JPG, JPEG, PNG" in html
    assert 'accept=".jpg,.jpeg,.png,' in html


def test_paperclip_opens_the_comment_file_input(client, team, task):
    client.force_login(team.owner)

    html = client.get(detail_url(task)).text

    # The label opens the file picker, so it must point to the input's id.
    assert '<label for="id_files" class="paperclip"' in html
    assert 'id="id_files"' in html


def test_task_page_links_files_to_the_file_url(client, team, task):
    comment = add_comment(actor=team.dev, task=task, body="Spec", files=[upload("spec.pdf")])
    attachment = comment.attachments.get()
    client.force_login(team.observer)

    html = client.get(detail_url(task)).text

    # A new tab, so the task page with a typed comment stays open.
    assert f'href="{file_url(attachment)}" target="_blank" rel="noopener">spec.pdf</a>' in html
    assert attachment.storage_key not in html


def test_task_page_shows_removed_file_without_name(client, team, task):
    attachment = add_comment(
        actor=team.dev, task=task, body="Spec", files=[upload("spec.pdf")]
    ).attachments.get()
    remove(attachment, team.admin)
    client.force_login(team.owner)

    html = client.get(detail_url(task)).text

    assert "File removed by" in html
    assert "spec.pdf" not in html


def remove(attachment, admin):
    CommentAttachment.objects.filter(pk=attachment.pk).update(
        removed_at=timezone.now(), removed_by=admin
    )


def file_url(attachment, project_id=None, kind=None):
    return reverse(
        "attachment_open",
        args=[
            project_id or attachment.comment.task.project_id,
            kind or attachment.kind,
            attachment.pk,
        ],
    )


@pytest.fixture
def attachment(team, task):
    return add_comment(
        actor=team.dev, task=task, body="", files=[upload("a.pdf")]
    ).attachments.get()


@pytest.fixture
def presigned(monkeypatch):
    """The storage URL is replaced: InMemoryStorage cannot presign."""
    monkeypatch.setattr(
        "comments.views.attachment_url", lambda a: f"https://s3.test/{a.storage_key}"
    )


def test_member_is_redirected_to_presigned_url(client, team, attachment, presigned):
    client.force_login(team.observer)

    response = client.get(file_url(attachment))

    assert response.status_code == 302
    assert response.url == f"https://s3.test/{attachment.storage_key}"


def test_file_opens_in_closed_project(client, team, attachment, presigned):
    team.project.closed_at = timezone.now()
    team.project.save()
    client.force_login(team.owner)

    assert client.get(file_url(attachment)).status_code == 302


def test_non_member_cannot_get_file_url(client, attachment, make_user, presigned):
    client.force_login(make_user("stranger"))

    assert client.get(file_url(attachment)).status_code == 404


def test_removed_member_cannot_get_file_url(client, team, attachment, presigned):
    team.dev_membership.status = "removed"
    team.dev_membership.removed_at = timezone.now()
    team.dev_membership.save()
    client.force_login(team.dev)

    assert client.get(file_url(attachment)).status_code == 404


def test_file_of_another_project_gets_404(client, team, attachment, make_project, presigned):
    other = make_project(owner=team.owner, name="Other")
    client.force_login(team.owner)

    assert client.get(file_url(attachment, project_id=other.pk)).status_code == 404


def test_removed_file_gets_404(client, team, attachment, presigned):
    remove(attachment, team.admin)
    client.force_login(team.owner)

    assert client.get(file_url(attachment)).status_code == 404


def test_unknown_kind_gets_404(client, team, attachment, presigned):
    client.force_login(team.owner)

    assert client.get(file_url(attachment, kind="note")).status_code == 404


def test_anonymous_user_is_sent_to_sign_in(client, attachment):
    response = client.get(file_url(attachment))

    assert response.status_code == 302
    assert "/accounts/login/" in response.url
