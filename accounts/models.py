from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q

from .account_codes import generate_account_code


class User(AbstractUser):
    # Not unique: several accounts may share one address.
    email = models.EmailField(blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # A default (not a registration-only step) so createsuperuser also gets a code.
    account_code = models.CharField(
        max_length=11, unique=True, editable=False, default=generate_account_code
    )

    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(email_verified_at__isnull=True) | ~Q(email=""),
                name="verified_email_not_empty",
            ),
        ]
        indexes = [
            # Password reset looks users up by email.
            models.Index(fields=["email"]),
        ]
