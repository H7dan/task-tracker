"""The outbox: emails wait here until they are sent (docs/architecture.md, Email)."""

from datetime import timedelta

from django.conf import settings
from django.db import models

# A failed email is retried at most this many times in total and not after this age.
MAX_ATTEMPTS = 5
MAX_AGE = timedelta(days=3)


class OutgoingEmail(models.Model):
    """An email waiting to be sent; the row is deleted once it is sent or dropped.

    The address is not stored: it is read from the user when the email is sent, so an
    email changed or removed in the meantime is never written to.
    """

    class Kind(models.TextChoices):
        VERIFY_EMAIL = "verify_email", "Email confirmation"
        MEMBER_LEFT = "member_left", "Member left"
        INVITATION = "invitation", "Invitation"
        TASK_ASSIGNED = "task_assigned", "Task assigned"
        REWORK = "rework", "Returned to rework"
        TESTING = "testing", "Ready for testing"
        COMMENT = "comment", "New comment"

    # CASCADE: an outbox row is not a domain record and must not keep a user from deletion.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="outgoing_emails"
    )
    kind = models.CharField(max_length=20, choices=Kind)
    subject = models.CharField(max_length=255)
    text_body = models.TextField()
    html_body = models.TextField()
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Oldest first; no extra index, because the table holds only waiting emails.
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.kind} #{self.pk}"


# The User field that switches each notification kind off; verify_email has none.
PREFERENCE_FIELDS = {
    OutgoingEmail.Kind.INVITATION: "notify_invitations",
    OutgoingEmail.Kind.TASK_ASSIGNED: "notify_assignments",
    OutgoingEmail.Kind.REWORK: "notify_rework",
    OutgoingEmail.Kind.TESTING: "notify_testing",
    OutgoingEmail.Kind.COMMENT: "notify_comments",
    OutgoingEmail.Kind.MEMBER_LEFT: "notify_member_left",
}
