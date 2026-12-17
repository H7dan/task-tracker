from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from .account_codes import generate_account_code


class User(AbstractUser):
    # Not unique: several accounts may share one address. Stored lowercase by accounts.services.
    email = models.EmailField(blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # A default (not a registration-only step) so createsuperuser gets a code too.
    account_code = models.CharField(
        max_length=10, unique=True, editable=False, default=generate_account_code
    )
    # Email switches, one per notification kind (notifications.models.PREFERENCE_FIELDS).
    notify_invitations = models.BooleanField(default=True)
    notify_assignments = models.BooleanField(default=True)
    notify_rework = models.BooleanField(default=True)
    notify_testing = models.BooleanField(default=True)
    notify_comments = models.BooleanField(default=True)
    notify_member_left = models.BooleanField(default=True)

    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            # "Alice" and "alice" would be easy to mix up when signing in.
            models.UniqueConstraint(
                Lower("username"),
                name="username_ci_unique",
                violation_error_message="A user with that username already exists.",
            ),
            models.CheckConstraint(
                condition=Q(email_verified_at__isnull=True) | ~Q(email=""),
                name="verified_email_not_empty",
            ),
        ]
        indexes = [
            # Password reset looks users up by email.
            models.Index(fields=["email"]),
        ]

    # The login is used only to sign in, and the account code only to receive invitations,
    # so neither is shown. Project pages show "Member N" for a user without a name.
    def __str__(self):
        return self.get_full_name() or "Unnamed user"
