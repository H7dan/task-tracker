"""The request contract over every URL of the site (Architecture: Request handling): sign-in,
project membership, and allowed HTTP methods. A new URL fails test_every_url_is_listed until
it gets a row in CONTRACT, so no URL can skip these checks."""

from types import SimpleNamespace

import pytest
from django.contrib.messages import get_messages
from django.urls import URLResolver, get_resolver, reverse

from comments.models import TaskAttachment
from config.errors import NOT_FOUND
from projects.services import invite_member
from tasks.services import create_task

pytestmark = pytest.mark.django_db

PUBLIC = "public"  # Open without signing in
USER = "user"  # Any signed-in user
MEMBER = "member"  # A member of the URL's project; others get 404
INVITEE = "invitee"  # The invited user only; others get 404

METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def project(s):
    return {"project_id": s.project.pk}


def task(s):
    return {"project_id": s.project.pk, "task_id": s.task.pk}


def membership(s):
    return {"project_id": s.project.pk, "membership_id": s.membership.pk}


def file(s):
    return {"project_id": s.project.pk, "kind": "task", "attachment_id": s.attachment.pk}


def none(s):
    return {}


# URL name: (allowed methods, access, URL arguments from the site fixture).
CONTRACT = {
    "home": (["GET"], USER, none),
    # Account pages
    "register": (["GET", "POST"], PUBLIC, none),
    "verify_email": (["GET", "POST"], PUBLIC, lambda s: {"token": "bad-token"}),
    "login": (["GET", "POST"], PUBLIC, none),
    # Public: a user whose session has expired can still press Log out.
    "logout": (["POST"], PUBLIC, none),
    "password_reset": (["GET", "POST"], PUBLIC, none),
    "password_reset_done": (["GET"], PUBLIC, none),
    "password_reset_confirm": (
        ["GET", "POST"],
        PUBLIC,
        lambda s: {"uidb64": "bad", "token": "bad-token"},
    ),
    "password_reset_complete": (["GET"], PUBLIC, none),
    "password_change": (["GET", "POST"], USER, none),
    "password_change_done": (["GET"], USER, none),
    "profile": (["GET", "POST"], USER, none),
    "profile_email": (["POST"], USER, none),
    "profile_email_resend": (["POST"], USER, none),
    "profile_notifications": (["POST"], USER, none),
    "invitation_list": (["GET"], USER, none),
    "invitation_accept": (["POST"], INVITEE, lambda s: {"invitation_id": s.invitation.pk}),
    # Projects
    "project_list": (["GET"], USER, none),
    "project_create": (["GET", "POST"], USER, none),
    "project_detail": (["GET"], MEMBER, project),
    "project_settings": (["GET", "POST"], MEMBER, project),
    "project_close": (["POST"], MEMBER, project),
    "project_reopen": (["POST"], MEMBER, project),
    "project_transfer": (["POST"], MEMBER, project),
    "project_leave": (["POST"], MEMBER, project),
    "project_members": (["GET"], MEMBER, project),
    "member_card": (["GET"], MEMBER, lambda s: {**project(s), "number": s.membership.number}),
    "project_member_remove": (["POST"], MEMBER, membership),
    "project_member_roles": (["POST"], MEMBER, membership),
    "project_invite": (["POST"], MEMBER, project),
    "project_invitation_revoke": (
        ["POST"],
        MEMBER,
        lambda s: {**project(s), "invitation_id": s.invitation.pk},
    ),
    # Tasks
    "task_list": (["GET"], MEMBER, project),
    "task_create": (["POST"], MEMBER, project),
    "task_detail": (["GET"], MEMBER, task),
    "task_edit": (["GET", "POST"], MEMBER, task),
    "task_claim": (["POST"], MEMBER, task),
    "task_transition": (["GET", "POST"], MEMBER, lambda s: {**task(s), "to_status": "todo"}),
    "task_assign": (["GET", "POST"], MEMBER, task),
    "task_tester": (["GET", "POST"], MEMBER, task),
    # Comments, files, and the audit log
    "comment_create": (["GET", "POST"], MEMBER, task),
    "task_follow": (["POST"], MEMBER, task),
    "task_unfollow": (["POST"], MEMBER, task),
    "attachment_open": (["GET"], MEMBER, file),
    "attachment_remove": (["POST"], MEMBER, file),
    "audit_log": (["GET"], MEMBER, project),
}


def url_names(patterns):
    """Names of the site's URLs. Django Admin keeps its own staff check, so it is left out."""
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            if pattern.namespace != "admin":
                yield from url_names(pattern.url_patterns)
        else:
            assert pattern.name, f"URL {pattern.pattern} has no name"
            yield pattern.name


@pytest.fixture
def site(make_project, make_user, add_member, monkeypatch):
    """A project with a member, a draft with a file, and a pending invitation; and an outsider
    who is neither a member nor the invitee, so every URL argument names a real object."""
    # InMemoryStorage cannot presign a file URL.
    monkeypatch.setattr("comments.views.attachment_url", lambda a: "https://s3.test/file")
    project = make_project()
    member = make_user("bob")
    task = create_task(actor=project.owner, project=project)
    return SimpleNamespace(
        project=project,
        owner=project.owner,
        membership=add_member(project, member),
        task=task,
        attachment=TaskAttachment.objects.create(
            task=task,
            uploaded_by=project.owner,
            storage_key="url-contract",
            original_filename="a.txt",
            mime_type="text/plain",
            size=1,
        ),
        invitation=invite_member(
            actor=project.owner, project=project, account_code=make_user("carol").account_code
        ),
        outsider=make_user("mallory"),
    )


def url_of(name, site):
    return reverse(name, kwargs=CONTRACT[name][2](site))


def names_with(*access):
    return [name for name, (_, kind, _) in CONTRACT.items() if kind in access]


def test_every_url_is_listed():
    assert sorted(url_names(get_resolver().url_patterns)) == sorted(CONTRACT)


@pytest.mark.parametrize("name", names_with(USER, MEMBER, INVITEE))
def test_url_requires_sign_in(client, site, name):
    method = CONTRACT[name][0][0]

    response = client.generic(method, url_of(name, site))

    assert response.status_code == 302
    assert response.url.startswith(f"{reverse('login')}?next=")


@pytest.mark.parametrize("name", names_with(PUBLIC))
def test_public_url_opens_without_sign_in(client, site, name):
    method = CONTRACT[name][0][0]

    response = client.generic(method, url_of(name, site))

    assert response.status_code in (200, 302)
    assert "next=" not in response.get("Location", "")


@pytest.mark.parametrize("name", names_with(MEMBER, INVITEE))
def test_outsider_gets_not_found(client, site, name):
    client.force_login(site.outsider)

    for method in CONTRACT[name][0]:
        response = client.generic(method, url_of(name, site))

        if method == "GET":
            assert response.status_code == 404
        else:  # After a form or an action button, the error opens in the dialog
            assert response.status_code == 302
            assert response.url == reverse("project_list")
            assert [m.message for m in get_messages(response.wsgi_request)] == [NOT_FOUND]


@pytest.mark.parametrize("name", names_with(MEMBER))
def test_member_reaches_the_same_url(client, site, name):
    # The same arguments resolve for a member, so the outsider's 404 is about membership.
    client.force_login(site.owner)

    response = client.generic(CONTRACT[name][0][0], url_of(name, site))

    assert response.status_code != 404


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("name", CONTRACT)
def test_url_allows_only_its_methods(client, site, name, method):
    # Signed in, so the method check is reached; the invitee may open the invitation.
    client.force_login(site.invitation.user if CONTRACT[name][1] == INVITEE else site.owner)

    response = client.generic(method, url_of(name, site))

    if method in CONTRACT[name][0]:
        assert response.status_code != 405
    else:
        assert response.status_code == 405
