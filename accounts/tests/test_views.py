import re

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import services
from accounts.models import User

pytestmark = pytest.mark.django_db

PASSWORD = "correct-horse-battery"


def make_user(username="alice", **fields):
    return User.objects.create_user(username=username, password=PASSWORD, **fields)


def test_registration_signs_user_in_and_redirects_to_profile(client):
    response = client.post(
        reverse("register"),
        {"username": "alice", "password": PASSWORD, "password_confirm": PASSWORD},
    )
    assert response.status_code == 302
    assert response.url == reverse("profile")
    assert client.get(reverse("profile")).context["user"].username == "alice"


def test_sign_in_redirects_to_project_list(client):
    make_user("alice")

    response = client.post(reverse("login"), {"username": "alice", "password": PASSWORD})

    assert response.status_code == 302
    assert response.url == reverse("project_list")


def test_registration_shows_service_errors_in_form(client):
    make_user("alice")
    response = client.post(
        reverse("register"),
        {"username": "ALICE", "password": PASSWORD, "password_confirm": PASSWORD},
    )
    assert response.status_code == 200
    assert "already exists" in response.content.decode()


def test_registration_page_passes_min_password_length_from_settings(client, settings):
    settings.AUTH_PASSWORD_VALIDATORS = [
        {
            "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
            "OPTIONS": {"min_length": 12},
        }
    ]
    content = client.get(reverse("register")).content.decode()
    assert '<script id="min-password-length" type="application/json">12</script>' in content


def test_profile_requires_sign_in(client):
    response = client.get(reverse("profile"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


def test_profile_shows_login(client):
    client.force_login(make_user("alice"))
    assert "Login: <strong>alice</strong>" in client.get(reverse("profile")).content.decode()


def test_saving_email_preferences_keeps_unchecked_switches_off(client):
    user = make_user()
    client.force_login(user)

    # A browser sends only checked boxes, so the missing ones are switched off.
    response = client.post(reverse("profile_notifications"), {"notify_comments": "on"})

    assert response.url == reverse("profile")
    user.refresh_from_db()
    assert user.notify_comments is True
    assert user.notify_invitations is user.notify_member_left is False
    page = client.get(response.url).content.decode()
    assert "Email preferences saved." in page


def test_email_preferences_note_depends_on_a_confirmed_address(client):
    note = "Emails are sent only to a confirmed address."
    user = make_user(email="a@example.com")
    client.force_login(user)
    page = client.get(reverse("profile")).content.decode()
    assert "<summary>Email notifications</summary>" in page
    assert note in page

    user.email_verified_at = timezone.now()
    user.save()
    assert note not in client.get(reverse("profile")).content.decode()


def test_unverified_user_sees_email_banner(client):
    client.force_login(make_user())
    assert "confirm an email" in client.get(reverse("profile")).content.decode()


def test_verify_email_get_changes_nothing_and_post_verifies(
    client, mailoutbox, django_capture_on_commit_callbacks
):
    user = make_user(email="a@example.com")
    with django_capture_on_commit_callbacks(execute=True):
        services.send_verification_email(user)
    url = re.search(r"https?://[^/]+(/\S+)", mailoutbox[0].body).group(1)

    assert client.get(url).status_code == 200
    user.refresh_from_db()
    assert user.email_verified_at is None

    client.post(url)
    user.refresh_from_db()
    assert user.email_verified_at is not None


# --- password reset limited to verified emails ---


def request_reset(client, email):
    return client.post(reverse("password_reset"), {"email": email})


def test_password_reset_mails_only_verified_accounts(client, mailoutbox):
    make_user("verified", email="shared@example.com", email_verified_at=timezone.now())
    make_user("unverified", email="shared@example.com")

    request_reset(client, "shared@example.com")

    assert len(mailoutbox) == 1
    assert '"verified"' in mailoutbox[0].body


def test_resend_sends_the_verification_email_again(
    client, mailoutbox, django_capture_on_commit_callbacks
):
    client.force_login(make_user(email="a@example.com"))

    with django_capture_on_commit_callbacks(execute=True):
        client.post(reverse("profile_email_resend"))

    assert [m.to for m in mailoutbox] == [["a@example.com"]]


def test_password_reset_email_has_html_version_with_the_link(client, mailoutbox):
    make_user("verified", email="a@example.com", email_verified_at=timezone.now())

    request_reset(client, "a@example.com")

    [message] = mailoutbox
    link = re.search(r"http://testserver/\S+", message.body).group(0)
    assert f'href="{link}"' in message.alternatives[0].content


def test_password_reset_sends_one_link_per_verified_account(client, mailoutbox):
    for name in ("alice", "bob"):
        make_user(name, email="shared@example.com", email_verified_at=timezone.now())

    request_reset(client, "shared@example.com")

    assert sorted(re.search(r'account "(\w+)"', m.body).group(1) for m in mailoutbox) == [
        "alice",
        "bob",
    ]


def test_password_reset_answer_does_not_reveal_whether_email_matched(client):
    make_user(email="a@example.com", email_verified_at=timezone.now())
    matched = request_reset(client, "a@example.com")
    unmatched = request_reset(client, "nobody@example.com")
    assert matched.status_code == unmatched.status_code == 302
    assert matched.url == unmatched.url


# --- step 3.2: pages on the shared form page ---


def test_login_page_links_to_password_reset(client):
    content = client.get(reverse("login")).content.decode()

    assert f'<a href="{reverse("password_reset")}">Forgot your password?</a>' in content


def test_password_reset_link_with_bad_token_explains_and_offers_new_one(client):
    url = reverse("password_reset_confirm", args=["MQ", "bad-token"])

    content = client.get(url).content.decode()

    assert "This link is invalid or has already been used." in content
    assert "<form" not in content.split("<main>")[1]


@pytest.mark.parametrize("name", ["login", "register"])
def test_sign_in_pages_forget_unsent_comments_of_the_tab(client, name):
    # Both pages sign a user in, who may not be the one that typed the saved comments.
    page = client.get(reverse(name)).content.decode()

    assert re.search(r'<script src="[^"]*js/transition-comment\.js" data-forget-all defer>', page)
