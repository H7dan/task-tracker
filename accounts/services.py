"""Account services: registration, email verification, profile changes, and code lookup."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from notifications.models import PREFERENCE_FIELDS, OutgoingEmail
from notifications.services import queue_email

from .account_codes import generate_account_code, normalize_account_code
from .models import User

ACCOUNT_CODE_ATTEMPTS = 5
EMAIL_VERIFICATION_MAX_AGE = timedelta(days=3)
# A salt keeps verification tokens from being valid for any other signed value.
EMAIL_VERIFICATION_SALT = "accounts.verify_email"
USERNAME_TAKEN = "A user with that username already exists."


def register_user(username, password):
    """Create a user with a fresh account code.

    Checks the username (format, uniqueness ignoring letter case) and the password
    (AUTH_PASSWORD_VALIDATORS), raising one ValidationError keyed by field with all
    problems. An account-code collision is retried with a new code up to
    ACCOUNT_CODE_ATTEMPTS times.
    """
    user = User(username=username, account_code=generate_account_code())
    user.set_password(password)

    # Collect both kinds of errors so the form shows them all at once.
    errors = {}
    try:
        # account_code is excluded: its collisions are handled by the retry below.
        user.full_clean(exclude=["account_code"])
    except ValidationError as e:
        errors = e.message_dict
    try:
        validate_password(password, user)
    except ValidationError as e:
        errors["password"] = e.messages
    if errors:
        raise ValidationError(errors)

    for attempt in range(1, ACCOUNT_CODE_ATTEMPTS + 1):
        try:
            # A savepoint: a failed INSERT must not break an outer transaction.
            with transaction.atomic():
                user.save()
            return user
        except IntegrityError:
            # Another request may have taken the username after full_clean().
            if User.objects.filter(username__iexact=username).exists():
                raise ValidationError({"username": USERNAME_TAKEN}) from None
            if attempt == ACCOUNT_CODE_ATTEMPTS:
                raise
            user.account_code = generate_account_code()


@transaction.atomic
def set_email(actor, email):
    """Set the actor's email, stored lowercase; an empty value removes it.

    A changed address clears email_verified_at, drops the verification emails still
    waiting for the old one, and gets a new verification email. The same address changes
    nothing. Raises ValidationError for an invalid address.
    """
    email = email.strip().lower()
    if email:
        validate_email(email)
    if email == actor.email:
        return actor
    actor.email = email
    actor.email_verified_at = None
    actor.save(update_fields=["email", "email_verified_at"])
    actor.outgoing_emails.filter(kind=OutgoingEmail.Kind.VERIFY_EMAIL).delete()
    if email:
        send_verification_email(actor)
    return actor


def send_verification_email(user):
    """Queue a signed link that confirms the user's current email; also used to resend it.

    Sent after the caller's transaction commits (notifications.services.queue_email).
    """
    token = signing.dumps({"user_id": user.pk, "email": user.email}, salt=EMAIL_VERIFICATION_SALT)
    url = settings.SITE_URL + reverse("verify_email", args=[token])
    queue_email(
        user,
        OutgoingEmail.Kind.VERIFY_EMAIL,
        "Confirm your email",
        "accounts/emails/verify_email",
        {"user": user, "url": url, "days": EMAIL_VERIFICATION_MAX_AGE.days},
    )


@transaction.atomic
def verify_email(token):
    """Mark the email from the token as verified if it is still the user's email.

    Raises ValidationError when the token is invalid, older than
    EMAIL_VERIFICATION_MAX_AGE, or names an email the user no longer has.
    Verifying an already verified email succeeds without changes.
    """
    try:
        data = signing.loads(
            token, salt=EMAIL_VERIFICATION_SALT, max_age=EMAIL_VERIFICATION_MAX_AGE
        )
    except signing.SignatureExpired:
        raise ValidationError("This link has expired. Request a new one in your profile.") from None
    except signing.BadSignature:
        raise ValidationError("This link is invalid.") from None

    # Lock the row so a concurrent email change cannot slip in between check and save.
    user = User.objects.select_for_update().filter(pk=data["user_id"]).first()
    if user is None:
        raise ValidationError("This link is invalid.")
    if user.email != data["email"]:
        raise ValidationError("Your email has changed since this link was sent.")
    if user.email_verified_at is None:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
    return user


@transaction.atomic
def update_profile(actor, first_name, last_name):
    """Update the actor's own first and last name."""
    actor.first_name = first_name
    actor.last_name = last_name
    actor.save(update_fields=["first_name", "last_name"])
    return actor


def update_email_preferences(actor, **switches):
    """Save the actor's own email switches; a name outside PREFERENCE_FIELDS is a TypeError."""
    unknown = set(switches) - set(PREFERENCE_FIELDS.values())
    if unknown:
        raise TypeError(f"Unknown email preferences: {', '.join(sorted(unknown))}")
    for field, value in switches.items():
        setattr(actor, field, value)
    actor.save(update_fields=list(switches))
    return actor


def find_user_by_account_code(code):
    """Return the active user with this account code, or None.

    The input is normalized, so lowercase codes and codes without the dash match.
    """
    return User.objects.filter(account_code=normalize_account_code(code), is_active=True).first()
