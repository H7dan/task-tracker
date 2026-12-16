import pytest
from django.urls import reverse
from django.utils import timezone

from comments.models import Comment
from comments.selectors import task_comments
from comments.services import add_comment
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
def test_non_member_gets_404(client, task, make_user, method):
    client.force_login(make_user("stranger"))

    response = getattr(client, method)(comments_url(task), {"body": "Hi"})

    assert response.status_code == 404
    assert not Comment.objects.exists()


def test_task_of_another_project_gets_404(client, team, task, make_project):
    other = make_project(owner=team.owner, name="Other")
    client.force_login(team.owner)

    response = client.post(reverse("comment_create", args=[other.pk, task.pk]), {"body": "Hi"})

    assert response.status_code == 404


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


def test_task_comments_load_authors_in_one_query(team, task, django_assert_num_queries):
    for name in ["owner", "dev", "tester"]:
        add_comment(actor=getattr(team, name), task=task, body="Hi")

    with django_assert_num_queries(1):
        assert [c.author.username for c in task_comments(task)] == ["owner", "dev", "tester"]
