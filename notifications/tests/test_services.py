import logging
from datetime import timedelta
from io import StringIO
from smtplib import SMTPException

import pytest
from django.core.mail import EmailMultiAlternatives
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from notifications import services
from notifications.models import MAX_AGE, MAX_ATTEMPTS, PREFERENCE_FIELDS, OutgoingEmail

Kind = OutgoingEmail.Kind
pytestmark = pytest.mark.django_db

VERIFIED = {"email": "a@example.com", "email_verified_at": "2026-01-01T00:00Z"}
NOW_VERIFIED = {"email_verified_at": "2026-01-01T00:00Z"}


def queue(user, kind=Kind.MEMBER_LEFT, project_name="Apollo"):
    """Queue a member-left email: a real notification template with a value to escape."""
    context = {"member": "Bob", "project": {"name": project_name}, "url": "http://x/members/"}
    return services.queue_email(user, kind, "Subject", "projects/emails/member_left", context)


@pytest.fixture
def fail_sending(monkeypatch):
    """Every send raises, as with a mail server that is down; returns the tried addresses."""
    tried = []

    def fail(message, *args, **kwargs):
        tried.append(message.to[0])
        raise SMTPException("Mail server is down")

    monkeypatch.setattr(EmailMultiAlternatives, "send", fail)
    return tried


# --- queue_email ---


def test_queued_email_is_sent_after_commit_with_text_and_html(
    make_user, mailoutbox, django_capture_on_commit_callbacks
):
    user = make_user(**VERIFIED)

    with django_capture_on_commit_callbacks(execute=True):
        email = queue(user)
        assert mailoutbox == []

    [message] = mailoutbox
    assert message.to == ["a@example.com"]
    assert message.subject == "Subject"
    assert message.body == email.text_body
    assert message.alternatives[0].content == email.html_body
    assert message.alternatives[0].mimetype == "text/html"
    assert not OutgoingEmail.objects.exists()


def test_rolled_back_change_leaves_no_email(make_user, mailoutbox):
    user = make_user(**VERIFIED)

    with pytest.raises(RuntimeError), transaction.atomic():
        queue(user)
        raise RuntimeError

    assert not OutgoingEmail.objects.exists()
    assert mailoutbox == []


@pytest.mark.parametrize(
    ("fields", "kind"),
    [
        ({}, Kind.MEMBER_LEFT),
        ({"email": "a@example.com"}, Kind.MEMBER_LEFT),
        ({}, Kind.VERIFY_EMAIL),
        (VERIFIED, Kind.VERIFY_EMAIL),
    ],
    ids=["no-email", "unverified-notification", "no-email-verify", "verified-verify"],
)
def test_nothing_is_queued_without_an_address_of_the_needed_state(make_user, fields, kind):
    user = make_user(**fields)

    assert queue(user, kind) is None
    assert not OutgoingEmail.objects.exists()


@pytest.mark.parametrize(("kind", "field"), PREFERENCE_FIELDS.items())
def test_nothing_is_queued_when_the_kind_is_switched_off(make_user, kind, field):
    user = make_user(**VERIFIED, **{field: False})

    assert queue(user, kind) is None
    assert not OutgoingEmail.objects.exists()


def test_switches_do_not_stop_the_confirmation_email(make_user):
    off = dict.fromkeys(PREFERENCE_FIELDS.values(), False)

    assert queue(make_user(email="a@example.com", **off), Kind.VERIFY_EMAIL) is not None


def test_every_notification_kind_has_a_switch():
    assert set(Kind) - set(PREFERENCE_FIELDS) == {Kind.VERIFY_EMAIL}


def test_html_escapes_values_and_text_keeps_them(make_user):
    email = queue(make_user(**VERIFIED), project_name="<b>Apollo</b>")

    assert "&lt;b&gt;Apollo&lt;/b&gt;" in email.html_body
    assert "<b>Apollo" not in email.html_body
    assert "<b>Apollo</b>" in email.text_body


def test_notification_footer_links_to_profile_switches(make_user):
    email = queue(make_user(**VERIFIED))

    for body in (email.text_body, email.html_body):
        assert "Change which emails you receive:" in body
        assert "http://127.0.0.1:8000/accounts/profile/" in body


def test_line_break_in_a_name_does_not_break_the_subject_header(
    make_user, mailoutbox, django_capture_on_commit_callbacks
):
    # A project name from a crafted POST may hold line breaks; a header must not.
    context = {"member": "Bob", "project": {"name": "Apollo"}, "url": "http://x/"}
    with django_capture_on_commit_callbacks(execute=True):
        services.queue_email(
            make_user(**VERIFIED),
            Kind.MEMBER_LEFT,
            "Bob left Apollo\r\nBcc: x@example.com",
            "projects/emails/member_left",
            context,
        )

    [message] = mailoutbox
    assert message.subject == "Bob left Apollo Bcc: x@example.com"


def test_long_subject_is_shortened_to_fit(make_user):
    # A member's full name and a project name together can be longer than the field.
    context = {"member": "Bob", "project": {"name": "Apollo"}, "url": "http://x/"}
    email = services.queue_email(
        make_user(**VERIFIED), Kind.MEMBER_LEFT, "x" * 400, "projects/emails/member_left", context
    )

    email.refresh_from_db()
    assert len(email.subject) == OutgoingEmail._meta.get_field("subject").max_length
    assert email.subject.endswith("…")


def test_after_a_failed_send_the_request_leaves_its_other_emails_waiting(
    make_user, fail_sending, django_capture_on_commit_callbacks
):
    # Each send would wait for the mail server's timeout, so one failure is enough.
    users = [make_user(name, email=f"{name}@example.com", **NOW_VERIFIED) for name in "ab"]

    with django_capture_on_commit_callbacks(execute=True):
        for user in users:
            queue(user)

    assert fail_sending == ["a@example.com"]
    assert [e.attempts for e in OutgoingEmail.objects.all()] == [1, 0]


def test_next_commit_tries_the_mail_server_again(
    make_user, fail_sending, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        queue(make_user("a", email="a@example.com", **NOW_VERIFIED))
    with django_capture_on_commit_callbacks(execute=True):
        queue(make_user("b", email="b@example.com", **NOW_VERIFIED))

    assert fail_sending == ["a@example.com", "b@example.com"]


def test_email_dropped_for_its_address_does_not_stop_the_others(
    make_user, mailoutbox, django_capture_on_commit_callbacks
):
    first = make_user("a", email="a@example.com", **NOW_VERIFIED)
    with django_capture_on_commit_callbacks(execute=True):
        queue(first)
        first.email_verified_at = None
        first.save()
        queue(make_user("b", email="b@example.com", **NOW_VERIFIED))

    assert [m.to for m in mailoutbox] == [["b@example.com"]]
    assert not OutgoingEmail.objects.exists()


# --- deliver ---


def test_failed_send_keeps_the_email_and_logs_without_address(
    make_user, fail_sending, django_capture_on_commit_callbacks, caplog
):
    with django_capture_on_commit_callbacks(execute=True):
        email = queue(make_user(**VERIFIED))

    email.refresh_from_db()
    assert email.attempts == 1
    [record] = caplog.records
    assert record.levelno == logging.WARNING
    assert f"member_left #{email.pk}" in record.getMessage()
    assert "SMTPException" in record.getMessage()
    assert "a@example.com" not in caplog.text


def test_last_failed_attempt_drops_the_email_with_an_error(make_user, fail_sending, caplog):
    email = queue(make_user(**VERIFIED))
    OutgoingEmail.objects.filter(pk=email.pk).update(attempts=MAX_ATTEMPTS - 1)

    assert services.deliver(email.pk) is False

    assert not OutgoingEmail.objects.exists()
    assert caplog.records[-1].levelno == logging.ERROR


def test_email_without_an_address_of_the_needed_state_is_dropped_unsent(make_user, mailoutbox):
    user = make_user(**VERIFIED)
    email = queue(user)
    user.email_verified_at = None
    user.save()

    assert services.deliver(email.pk) is False

    assert not OutgoingEmail.objects.exists()
    assert mailoutbox == []


def test_kind_switched_off_before_the_send_is_dropped_unsent(make_user, mailoutbox):
    # A retry comes up to 3 days later; the user's choice since then wins.
    user = make_user(**VERIFIED)
    email = queue(user)
    user.notify_member_left = False
    user.save()

    assert services.deliver(email.pk) is False

    assert not OutgoingEmail.objects.exists()
    assert mailoutbox == []


def test_inactive_user_gets_no_notification(make_user, mailoutbox):
    user = make_user(**VERIFIED)
    email = queue(user)
    user.is_active = False
    user.save()

    assert services.deliver(email.pk) is False
    assert queue(user) is None

    assert not OutgoingEmail.objects.exists()
    assert mailoutbox == []


def test_inactive_user_still_gets_the_confirmation_email(make_user):
    user = make_user(email="a@example.com", is_active=False)

    assert queue(user, Kind.VERIFY_EMAIL) is not None


def test_missing_email_is_not_sent(mailoutbox):
    assert services.deliver(999) is False
    assert mailoutbox == []


# --- send_pending_emails ---


def test_pending_emails_are_sent_oldest_first_and_old_ones_dropped(make_user, mailoutbox, caplog):
    first = make_user("first", email="first@example.com", email_verified_at=timezone.now())
    second = make_user("second", email="second@example.com", email_verified_at=timezone.now())
    old = make_user("old", email="old@example.com", email_verified_at=timezone.now())
    now = timezone.now()
    for user, age in [(second, timedelta(hours=1)), (first, timedelta(hours=2)), (old, MAX_AGE)]:
        email = queue(user)
        OutgoingEmail.objects.filter(pk=email.pk).update(created_at=now - age)

    assert services.send_pending_emails() == (2, 0, 1)

    assert [m.to for m in mailoutbox] == [["first@example.com"], ["second@example.com"]]
    assert not OutgoingEmail.objects.exists()
    assert [r.levelno for r in caplog.records] == [logging.ERROR]
    assert "old@example.com" not in caplog.text


def test_pending_emails_stop_at_the_first_failed_send(make_user, fail_sending):
    for name in "ab":
        queue(make_user(name, email=f"{name}@example.com", **NOW_VERIFIED))

    assert services.send_pending_emails() == (0, 2, 0)
    assert fail_sending == ["a@example.com"]
    assert [e.attempts for e in OutgoingEmail.objects.all()] == [1, 0]


def test_command_prints_the_counts(make_user):
    queue(make_user(**VERIFIED))
    out = StringIO()

    call_command("send_pending_emails", stdout=out)

    assert out.getvalue().strip() == "Sent: 1, failed: 0, dropped: 0."
