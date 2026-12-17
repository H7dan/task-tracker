import pytest
from django.urls import reverse
from django.utils import timezone

pytestmark = pytest.mark.django_db


def test_admin_cannot_change_a_verified_email(admin_client, make_user):
    # A changed address would stay verified, so password reset could go to an address nobody
    # confirmed; users change their email in the profile, where it is verified again.
    user = make_user("bob", email="bob@example.com", email_verified_at=timezone.now())
    joined = timezone.localtime(user.date_joined)

    response = admin_client.post(
        reverse("admin:accounts_user_change", args=[user.pk]),
        {
            "username": "bob",
            "first_name": "",
            "last_name": "",
            "email": "mallory@example.com",
            "is_active": "on",
            "date_joined_0": joined.strftime("%Y-%m-%d"),
            "date_joined_1": joined.strftime("%H:%M:%S"),
        },
    )

    assert response.status_code == 302  # Saved; the form had no errors
    user.refresh_from_db()
    assert (user.email, user.email_verified_at is not None) == ("bob@example.com", True)
