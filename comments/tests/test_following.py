"""Following a task's comments, and the comment emails (step 4.3)."""

import pytest
from django.contrib.messages import get_messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from comments.models import TaskSubscription
from comments.selectors import comment_recipients, is_following
from comments.services import CLOSED_TASK, add_comment, follow_task, unfollow_task
from comments.tests.files import upload
from notifications.models import OutgoingEmail
from projects.services import leave_project, remove_member
from tasks.models import Task

Kind = OutgoingEmail.Kind
Status = Task.Status

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def verified_team(team):
    """Every member gets a verified address, so only the services decide who is emailed."""
    for user in (value for value in vars(team).values() if isinstance(value, User)):
        user.email, user.email_verified_at = f"{user.username}@example.com", timezone.now()
        user.save()


@pytest.fixture
def task(team, task_in):
    return task_in(Status.IN_PROGRESS, assignee=team.dev, developer=team.dev)


def followers(task):
    return sorted(
        TaskSubscription.objects.filter(task=task).values_list("user__username", flat=True)
    )


def queued():
    return sorted(e.user.username for e in OutgoingEmail.objects.filter(kind=Kind.COMMENT))


# --- follow and unfollow ---


def test_follow_creates_one_row(team, task):
    first = follow_task(actor=team.observer, task=task)
    second = follow_task(actor=team.observer, task=task)

    assert first == second
    assert followers(task) == ["observer"]
    assert is_following(team.observer, task)


def test_unfollow_deletes_the_row_and_tolerates_none(team, task):
    follow_task(actor=team.observer, task=task)

    unfollow_task(actor=team.observer, task=task)
    unfollow_task(actor=team.observer, task=task)

    assert followers(task) == []
    assert not is_following(team.observer, task)


@pytest.mark.parametrize("service", [follow_task, unfollow_task])
def test_non_member_cannot_follow_or_unfollow(task, make_user, service):
    with pytest.raises(PermissionDenied):
        service(actor=make_user("stranger"), task=task)


@pytest.mark.parametrize("service", [follow_task, unfollow_task])
def test_closed_task_rejects_follow_changes(team, task_in, service):
    with pytest.raises(ValidationError):
        service(actor=team.observer, task=task_in(Status.CLOSED))


@pytest.mark.parametrize("service", [follow_task, unfollow_task])
def test_closed_project_rejects_follow_changes(team, task, service):
    team.project.closed_at = timezone.now()
    team.project.save()

    with pytest.raises(ValidationError):
        service(actor=team.observer, task=task)


def test_assignee_cannot_unfollow(team, task):
    follow_task(actor=team.dev, task=task)

    with pytest.raises(ValidationError, match="The assignee always receives comment emails."):
        unfollow_task(actor=team.dev, task=task)
    assert followers(task) == ["dev"]


# --- comments make followers and send emails ---


def test_author_becomes_a_follower(team, task):
    add_comment(actor=team.observer, task=task, body="Hi")
    add_comment(actor=team.observer, task=task, body="Again")

    assert followers(task) == ["observer"]


def test_recipients_are_assignee_and_followers_without_author(team, task):
    follow_task(actor=team.dev, task=task)  # The assignee follows too: one email only
    follow_task(actor=team.tester, task=task)
    follow_task(actor=team.manager, task=task)

    assert sorted(u.username for u in comment_recipients(task, team.manager)) == ["dev", "tester"]


def test_comment_emails_assignee_and_followers(team, task):
    follow_task(actor=team.tester, task=task)

    add_comment(actor=team.observer, task=task, body="Hi")

    assert queued() == ["dev", "tester"]


def test_assignee_commenting_is_not_emailed(team, task):
    follow_task(actor=team.tester, task=task)

    add_comment(actor=team.dev, task=task, body="Hi")

    assert queued() == ["tester"]


def test_switched_off_follower_gets_no_email(team, task):
    team.tester.notify_comments = False
    team.tester.save()
    follow_task(actor=team.tester, task=task)

    add_comment(actor=team.observer, task=task, body="Hi")

    assert queued() == ["dev"]


def test_comment_email_content(team, task):
    comment = add_comment(actor=team.observer, task=task, body="First line\nSecond <b>line</b>")

    email = OutgoingEmail.objects.get()
    assert email.subject == f"New comment on Task #{task.pk} — Apollo"
    assert f"commented on Task #{task.pk}:" in email.text_body
    assert "First line\nSecond <b>line</b>" in email.text_body
    assert "Second &lt;b&gt;line&lt;/b&gt;" in email.html_body
    assert "attached" not in email.text_body
    url = f"http://127.0.0.1:8000/projects/{task.project_id}/tasks/{task.pk}/#comment-{comment.pk}"
    assert url in email.text_body
    assert url in email.html_body


@pytest.mark.parametrize(("count", "text"), [(1, "1 file attached"), (2, "2 files attached")])
def test_comment_email_counts_files_without_names(team, task, count, text):
    files = [upload(f"secret-{n}.png") for n in range(count)]

    add_comment(actor=team.observer, task=task, body="", files=files)

    email = OutgoingEmail.objects.get()
    assert text in email.text_body
    assert text in email.html_body
    assert "secret" not in email.text_body + email.html_body


def test_rejected_comment_queues_nothing(team, task_in):
    with pytest.raises(ValidationError):
        add_comment(actor=team.observer, task=task_in(Status.CLOSED, assignee=None), body="Hi")
    assert not OutgoingEmail.objects.exists()


# --- membership end ---


def test_removal_ends_follows_in_the_project_only(team, task, make_project, add_member):
    other = make_project(owner=team.owner, name="Other")
    add_member(other, team.observer)
    other_task = Task.objects.create(project=other, created_by=team.owner)
    follow_task(actor=team.observer, task=task)
    follow_task(actor=team.observer, task=other_task)

    remove_member(actor=team.owner, membership=team.observer_membership)

    assert followers(task) == []
    assert followers(other_task) == ["observer"]


def test_leaving_ends_follows(team, task):
    follow_task(actor=team.observer, task=task)

    leave_project(actor=team.observer, project=team.project)

    assert followers(task) == []


# --- pages ---


def detail_url(task):
    return reverse("task_detail", args=[task.project_id, task.pk])


def banner(response):
    return [m.message for m in get_messages(response.wsgi_request)]


def test_follow_redirects_to_comments(client, team, task):
    client.force_login(team.observer)

    response = client.post(reverse("task_follow", args=[task.project_id, task.pk]))

    assert response.url == f"{detail_url(task)}#comments"
    assert banner(response) == ["You follow the comments of this task."]
    assert is_following(team.observer, task)


def test_unfollow_redirects_to_comments(client, team, task):
    follow_task(actor=team.observer, task=task)
    client.force_login(team.observer)

    response = client.post(reverse("task_unfollow", args=[task.project_id, task.pk]))

    assert response.url == f"{detail_url(task)}#comments"
    assert banner(response) == ["You no longer follow the comments of this task."]
    assert not is_following(team.observer, task)


def test_follow_error_is_shown_on_the_task_page(client, team, task_in):
    task = task_in(Status.CLOSED)
    client.force_login(team.observer)

    response = client.post(reverse("task_follow", args=[task.project_id, task.pk]))

    assert response.url == f"{detail_url(task)}#comments"
    assert banner(response) == [CLOSED_TASK]
    assert not is_following(team.observer, task)


def test_task_page_shows_the_follow_control(client, team, task):
    client.force_login(team.observer)
    assert "Follow comments" in client.get(detail_url(task)).text

    follow_task(actor=team.observer, task=task)
    assert "Unfollow comments" in client.get(detail_url(task)).text

    client.force_login(team.dev)
    html = client.get(detail_url(task)).text
    assert "You receive comment emails as the assignee." in html
    assert "Follow comments" not in html
    assert "Unfollow comments" not in html


def test_closed_task_page_has_no_follow_control(client, team, task_in):
    client.force_login(team.observer)

    html = client.get(detail_url(task_in(Status.CLOSED))).text

    assert "Follow comments" not in html
    assert 'id="comments"' in html
