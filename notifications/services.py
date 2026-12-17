"""The outbox: queue an email in the change's transaction, send it after the commit.

Rules: docs/architecture.md, Email. A row lives until its email is sent or dropped, so
a mail server that is down loses nothing: send_pending_emails retries the rest.
"""

import logging
import threading

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.text import Truncator

from .models import MAX_AGE, MAX_ATTEMPTS, PREFERENCE_FIELDS, OutgoingEmail

logger = logging.getLogger(__name__)

# Outcomes of one delivery: only FAILED tells that the mail server did not take the email.
SENT, FAILED, SKIPPED = "sent", "failed", "skipped"


class _Batch:
    """Emails delivered one after another, by one commit or one run of send_pending_emails.

    After a failed send, the rest of the batch is not tried: each try could wait for the
    whole SMTP timeout, so a request would hang for the timeout once per email. The
    emails stay waiting for the next run of send_pending_emails.
    """

    def __init__(self):
        self.started = False
        self.failed = False

    def deliver(self, email_id):
        self.started = True
        if self.failed:
            return SKIPPED
        outcome = _deliver(email_id)
        self.failed = outcome == FAILED
        return outcome


# The batch that emails queued in this thread join until its commit starts sending them.
# A rolled-back transaction leaves its batch unstarted, and the next one simply reuses it.
_local = threading.local()


def _commit_batch():
    batch = getattr(_local, "batch", None)
    if batch is None or batch.started:
        batch = _local.batch = _Batch()
    return batch


def _address(user, kind):
    """The address to send the kind to, or None when the user must not get it now.

    A confirmation goes only to an address still waiting for it, even of an inactive
    user; a notification only to a confirmed address of an active user who has not
    switched its kind off (docs/data-model.md, User). Checked when the email is queued
    and again when it is sent, because a retry may come days later.
    """
    if not user.email:
        return None
    if kind == OutgoingEmail.Kind.VERIFY_EMAIL:
        return user.email if user.email_verified_at is None else None
    if not user.is_active or user.email_verified_at is None:
        return None
    return user.email if getattr(user, PREFERENCE_FIELDS[kind]) else None


def queue_email(user, kind, subject, template, context):
    """Create an outgoing email for user and send it after the current transaction commits.

    Renders <template>.txt and <template>.html with context plus profile_url, the link to
    the email switches in the notification footer. Returns None without a row when the
    user must not get the kind (_address).
    Callers choose the recipients and leave the actor out.
    """
    if _address(user, kind) is None:
        return None
    context = {**context, "profile_url": settings.SITE_URL + reverse("profile")}
    email = OutgoingEmail.objects.create(
        user=user,
        kind=kind,
        # Names may hold line breaks, which a header must not, and together can be longer
        # than the field.
        subject=Truncator(" ".join(subject.split())).chars(
            OutgoingEmail._meta.get_field("subject").max_length
        ),
        text_body=render_to_string(f"{template}.txt", context),
        html_body=render_to_string(f"{template}.html", context),
    )
    batch = _commit_batch()
    transaction.on_commit(lambda: batch.deliver(email.pk))
    return email


def deliver(email_id):
    """Send one outgoing email and delete its row; return whether it was sent."""
    return _deliver(email_id) == SENT


@transaction.atomic
def _deliver(email_id):
    """Send one outgoing email and delete its row; return SENT, FAILED, or SKIPPED.

    A row locked by another sender is skipped, so one email is never sent twice. A row
    whose user must no longer get it (_address) is deleted unsent. A failed
    send counts an attempt and is logged without the address; the last allowed attempt
    drops the row. Sending errors are never raised: the change is already saved.
    """
    email = (
        OutgoingEmail.objects.select_for_update(skip_locked=True, of=("self",))
        .select_related("user")
        .filter(pk=email_id)
        .first()
    )
    if email is None:
        return SKIPPED
    address = _address(email.user, email.kind)
    if address is None:
        email.delete()
        return SKIPPED

    message = EmailMultiAlternatives(subject=email.subject, body=email.text_body, to=[address])
    message.attach_alternative(email.html_body, "text/html")
    try:
        message.send()
    except Exception as e:  # noqa: BLE001 - any failure of the mail server is retried later
        # Logged by kind and ID, never by address (docs/architecture.md, Error handling).
        label = str(email)
        email.attempts += 1
        if email.attempts >= MAX_ATTEMPTS:
            email.delete()
            logger.error(
                "Email %s dropped after %d failed attempts: %s",
                label,
                email.attempts,
                type(e).__name__,
            )
        else:
            email.save(update_fields=["attempts"])
            logger.warning(
                "Email %s failed, attempt %d: %s", label, email.attempts, type(e).__name__
            )
        return FAILED
    email.delete()
    return SENT


def send_pending_emails():
    """Drop emails older than MAX_AGE, then send the rest, oldest first, as one batch.

    Returns (sent, failed, dropped): dropped counts the emails too old to send; failed
    counts every other email not sent now, including the rest of the batch after a failed
    send and the emails deliver skipped or deleted.
    """
    old = OutgoingEmail.objects.filter(created_at__lte=timezone.now() - MAX_AGE)
    dropped = 0
    for email in old:
        # One by one, with a log record each, as for any other dropped email; the label is
        # taken first, because delete() clears the ID.
        label = str(email)
        email.delete()
        logger.error("Email %s dropped: not sent within %d days", label, MAX_AGE.days)
        dropped += 1
    batch = _Batch()
    outcomes = [batch.deliver(pk) for pk in OutgoingEmail.objects.values_list("pk", flat=True)]
    sent = outcomes.count(SENT)
    return sent, len(outcomes) - sent, dropped
