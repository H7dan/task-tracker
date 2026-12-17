"""Two senders at once: the request after its commit and send_pending_emails."""

import threading

import pytest
from django.db import connection, transaction

from notifications import services
from notifications.models import OutgoingEmail

pytestmark = pytest.mark.django_db(transaction=True)


def test_email_locked_by_another_sender_is_skipped(make_user, mailoutbox):
    user = make_user(email="a@example.com", email_verified_at="2026-01-01T00:00Z")
    email = OutgoingEmail.objects.create(
        user=user, kind=OutgoingEmail.Kind.MEMBER_LEFT, subject="S", text_body="T", html_body="H"
    )
    results = []

    def other_sender():
        try:
            results.append(services.deliver(email.pk))
        finally:
            connection.close()

    with transaction.atomic():
        # This sender holds the row, as during a slow SMTP send.
        OutgoingEmail.objects.select_for_update().get(pk=email.pk)
        thread = threading.Thread(target=other_sender)
        thread.start()
        # A sender that waited for the lock instead of skipping would still be running.
        thread.join(timeout=5)

    assert results == [False]
    assert mailoutbox == []
    assert OutgoingEmail.objects.filter(pk=email.pk).exists()
