from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from .account_codes import generate_account_code


class User(AbstractUser):
    # Not unique: several accounts may share one address. Stored lowercase by accounts.services.
    email = models.EmailField(blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # A default (not a registration-only step) so createsuperuser also gets a code.
    account_code = models.CharField(
        max_length=11, unique=True, editable=False, default=generate_account_code
    )

    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            # "Alice" and "alice" would look like the same person to other users.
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
