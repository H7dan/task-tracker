import re
import time

import pytest
from django.core import signing
from django.core.exceptions import ValidationError

from accounts import services
from accounts.models import User

pytestmark = pytest.mark.django_db

STRONG_PASSWORD = "correct-horse-battery"


def make_user(username="alice", **fields):
    return User.objects.create_user(username=username, password=STRONG_PASSWORD, **fields)


def link_token(message):
    return re.search(r"/verify-email/([^/]+)/", message.body).group(1)


# --- register_user ---


def test_register_user_creates_user_with_hashed_password():
    user = services.register_user(username="alice", password=STRONG_PASSWORD)
    assert user.pk is not None
    assert user.check_password(STRONG_PASSWORD)


def test_register_rejects_username_differing_only_in_case():
    make_user("alice")
    with pytest.raises(ValidationError) as exc:
        services.register_user(username="Alice", password=STRONG_PASSWORD)
    assert "already exists" in str(exc.value)


def test_register_rejects_weak_password_under_password_key():
    with pytest.raises(ValidationError) as exc:
        services.register_user(username="alice", password="123")
    assert "password" in exc.value.message_dict


def test_register_retries_when_account_code_is_taken(monkeypatch):
    taken = make_user("bob").account_code
    codes = iter([taken, "ABCDE-FGHJK"])
    monkeypatch.setattr(services, "generate_account_code", lambda: next(codes))

    user = services.register_user(username="alice", password=STRONG_PASSWORD)

    assert user.account_code == "ABCDE-FGHJK"


# --- set_email ---


def test_set_email_normalizes_resets_verification_and_mails_after_commit(
    django_capture_on_commit_callbacks, mailoutbox
):
    user = make_user(email="old@example.com", email_verified_at="2026-01-01T00:00Z")

    with django_capture_on_commit_callbacks(execute=True):
        services.set_email(actor=user, email="  New@Example.COM ")

    user.refresh_from_db()
    assert user.email == "new@example.com"
    assert user.email_verified_at is None
    assert [m.to for m in mailoutbox] == [["new@example.com"]]


def test_set_email_sends_nothing_before_commit(django_capture_on_commit_callbacks, mailoutbox):
    user = make_user()
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        services.set_email(actor=user, email="a@example.com")
    assert len(callbacks) == 1
    assert mailoutbox == []


def test_set_empty_email_removes_it_without_mail(django_capture_on_commit_callbacks, mailoutbox):
    user = make_user(email="a@example.com", email_verified_at="2026-01-01T00:00Z")
    with django_capture_on_commit_callbacks(execute=True):
        services.set_email(actor=user, email="")
    user.refresh_from_db()
    assert (user.email, user.email_verified_at) == ("", None)
    assert mailoutbox == []


# --- verify_email ---


def test_verification_link_verifies_current_email(mailoutbox):
    user = make_user(email="a@example.com")
    services.send_verification_email(user)

    services.verify_email(link_token(mailoutbox[0]))

    user.refresh_from_db()
    assert user.email_verified_at is not None


def test_verification_link_stops_working_after_email_change(mailoutbox):
    user = make_user(email="a@example.com")
    services.send_verification_email(user)
    services.set_email(actor=user, email="b@example.com")

    with pytest.raises(ValidationError, match="changed"):
        services.verify_email(link_token(mailoutbox[0]))
    user.refresh_from_db()
    assert user.email_verified_at is None


def test_expired_verification_link_is_rejected(monkeypatch):
    user = make_user(email="a@example.com")
    four_days_ago = time.time() - 4 * 24 * 3600
    monkeypatch.setattr(signing.time, "time", lambda: four_days_ago)
    token = signing.dumps(
        {"user_id": user.pk, "email": user.email}, salt=services.EMAIL_VERIFICATION_SALT
    )
    monkeypatch.undo()

    with pytest.raises(ValidationError, match="expired"):
        services.verify_email(token)


def test_tampered_verification_link_is_rejected():
    user = make_user(email="a@example.com")
    # Same payload signed without the salt, as an attacker reusing another signed value would.
    token = signing.dumps({"user_id": user.pk, "email": user.email})
    with pytest.raises(ValidationError, match="invalid"):
        services.verify_email(token)


# --- find_user_by_account_code ---


@pytest.mark.parametrize("transform", [str, str.lower, lambda c: f"  {c.replace('-', '')} "])
def test_find_user_by_account_code_normalizes_input(transform):
    user = make_user()

    assert services.find_user_by_account_code(transform(user.account_code)) == user


def test_find_user_by_account_code_skips_inactive_users():
    user = make_user(is_active=False)

    assert services.find_user_by_account_code(user.account_code) is None


def test_find_user_by_account_code_returns_none_for_unknown_code():
    assert services.find_user_by_account_code("AAAAA-AAAAA") is None
