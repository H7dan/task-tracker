"""The error contract: one helper for service errors, the error dialog, and errors after POST
(Architecture: Error handling)."""

import pytest
from django.contrib.messages import get_messages
from django.contrib.messages.storage.cookie import CookieStorage
from django.core.exceptions import ValidationError
from django.urls import reverse

from accounts.forms import RegistrationForm
from config.errors import NOT_FOUND, PERMISSION_DENIED, show_error

pytestmark = pytest.mark.django_db


@pytest.fixture
def request_with_messages(rf):
    request = rf.post("/")
    request._messages = CookieStorage(request)
    return request


def texts(request):
    return [(m.level_tag, m.message) for m in get_messages(request)]


def test_show_error_shows_every_message(request_with_messages):
    show_error(request_with_messages, ValidationError(["First.", "Second."]))

    assert texts(request_with_messages) == [("error", "First."), ("error", "Second.")]


def test_show_error_on_a_form_opens_the_dialog(request_with_messages):
    form = RegistrationForm({"username": "bob", "password": "a", "password_confirm": "a"})
    form.is_valid()

    show_error(request_with_messages, ValidationError("The project is closed."), form)

    assert texts(request_with_messages) == [("error", "The project is closed.")]
    assert not form.non_field_errors()


def test_show_error_keeps_field_errors_under_the_field(request_with_messages):
    form = RegistrationForm({"username": "bob", "password": "a", "password_confirm": "a"})
    form.is_valid()

    show_error(request_with_messages, ValidationError({"username": "Taken."}), form)

    assert form.errors["username"] == ["Taken."]
    assert texts(request_with_messages) == []


def section(content, start, end):
    """The part of the page from start to end, or "" when the page has no start."""
    if start not in content:
        return ""
    return content.split(start, 1)[1].split(end, 1)[0]


def dialog_and_banner(content):
    """The error dialog and the success banner of a page (base.html)."""
    return (
        section(content, '<dialog id="error-dialog"', "</dialog>"),
        section(content, '<ul class="messages">', "</ul>"),
    )


def test_error_opens_in_the_dialog(client, make_project):
    project = make_project()
    client.force_login(project.owner)
    client.post(reverse("project_close", args=[project.pk]), follow=True)  # shows its banner

    response = client.post(reverse("project_close", args=[project.pk]), follow=True)

    dialog, banner = dialog_and_banner(response.content.decode())
    assert "The project is already closed." in dialog
    assert banner == ""


def test_success_is_a_banner(client, make_project):
    project = make_project()
    client.force_login(project.owner)

    response = client.post(reverse("project_close", args=[project.pk]), follow=True)

    dialog, banner = dialog_and_banner(response.content.decode())
    assert "The project is closed." in banner
    assert dialog == ""


# PermissionDenied and Http404 after POST


def messages_of(response):
    return [m.message for m in get_messages(response.wsgi_request)]


@pytest.fixture
def admin_client(client, make_project, make_user, add_member):
    """A project administrator, who may not close the project: only the owner may."""
    project = make_project()
    admin = make_user("admin")
    add_member(project, admin, "project_admin")
    client.force_login(admin)
    client.project = project
    return client


def test_permission_denied_returns_to_the_page(admin_client):
    project = admin_client.project
    settings_url = reverse("project_settings", args=[project.pk])

    response = admin_client.post(
        reverse("project_close", args=[project.pk]),
        headers={"referer": f"http://testserver{settings_url}"},
    )

    assert response.url == settings_url
    assert messages_of(response) == [PERMISSION_DENIED]


def test_not_found_returns_to_the_page_with_its_query(admin_client):
    project = admin_client.project
    list_url = reverse("task_list", args=[project.pk]) + "?filter=all&page=2"

    response = admin_client.post(
        reverse("project_invitation_revoke", args=[project.pk, 999]),
        headers={"referer": f"http://testserver{list_url}"},
    )

    assert response.url == list_url
    assert messages_of(response) == [NOT_FOUND]


@pytest.mark.parametrize(
    "referer",
    [
        None,
        "http://evil.example/projects/",  # another site
        "http://testserver/no-such-page/",  # not a page of the application
    ],
)
def test_without_a_page_to_return_to_goes_to_the_project_list(admin_client, referer):
    project = admin_client.project
    headers = {"referer": referer} if referer else {}

    response = admin_client.post(reverse("project_close", args=[project.pk]), headers=headers)

    assert response.url == reverse("project_list")
    assert messages_of(response) == [PERMISSION_DENIED]


def test_page_of_a_project_the_user_left_goes_to_the_project_list(client, make_project, make_user):
    # A non-member posts from a page of the project: that page would be a 404 now.
    project = make_project()
    client.force_login(make_user("stranger"))
    task_list_url = reverse("task_list", args=[project.pk])

    response = client.post(
        reverse("task_create", args=[project.pk]),
        headers={"referer": f"http://testserver{task_list_url}"},
    )

    assert response.url == reverse("project_list")
    assert messages_of(response) == [NOT_FOUND]


def test_get_keeps_the_error_page(admin_client):
    project = admin_client.project

    response = admin_client.get(reverse("task_detail", args=[project.pk, 999]))

    assert response.status_code == 404
    assert messages_of(response) == []


def test_form_page_that_fails_again_returns_to_its_task(client, make_project, post_error):
    # The task moved on while its transition form was open: the form page is a 404 now too.
    from tasks.services import create_task

    project = make_project()
    task = create_task(actor=project.owner, project=project)
    client.force_login(project.owner)
    form_url = reverse("task_transition", args=[project.pk, task.pk, "done"])

    response = client.post(form_url, headers={"referer": f"http://testserver{form_url}"})

    assert post_error(response) == (
        reverse("task_detail", args=[project.pk, task.pk]),
        [NOT_FOUND],
    )


def test_form_page_without_a_task_returns_to_its_project(admin_client, post_error):
    # The administrator role was revoked while the settings form was open.
    project = admin_client.project
    admin_client.project.memberships.get(user__username="admin").roles.all().delete()
    settings_url = reverse("project_settings", args=[project.pk])

    response = admin_client.post(
        settings_url,
        {"name": "New name", "description": ""},
        headers={"referer": f"http://testserver{settings_url}"},
    )

    assert post_error(response) == (
        reverse("project_detail", args=[project.pk]),
        [PERMISSION_DENIED],
    )


def test_page_that_fails_after_the_return_goes_to_its_task(
    client, make_project, make_user, add_member
):
    # The user lost the right to edit the draft while its edit page was open and pressed a
    # button that posts elsewhere: the edit page would be a 403 now too.
    from tasks.services import create_task

    project = make_project()
    task = create_task(actor=project.owner, project=project)
    member = make_user("bob")
    add_member(project, member)
    client.force_login(member)
    edit_url = reverse("task_edit", args=[project.pk, task.pk])

    response = client.post(
        reverse("task_create", args=[project.pk]),
        headers={"referer": f"http://testserver{edit_url}"},
        follow=True,
    )

    assert [url for url, _ in response.redirect_chain] == [
        edit_url,
        reverse("task_detail", args=[project.pk, task.pk]),
    ]
    assert response.status_code == 200
    assert PERMISSION_DENIED in dialog_and_banner(response.text)[0]
    # Only the page opened right after the failed POST is replaced.
    assert client.get(edit_url).status_code == 403
