from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from config.errors import NOT_FOUND
from projects.services import invite_member

pytestmark = pytest.mark.django_db


def invite(project, user):
    return invite_member(actor=project.owner, project=project, account_code=user.account_code)


def test_invitation_list_shows_only_own_pending_invitations(client, make_project, make_user):
    bob = make_user("bob")
    invite(make_project(name="Apollo"), bob)
    expired = invite(make_project(owner=make_user("dave"), name="Gemini"), bob)
    expired.expires_at = timezone.now() - timedelta(seconds=1)
    expired.save()
    invite(make_project(owner=make_user("erin"), name="Mercury"), make_user("carol"))
    client.force_login(bob)

    content = client.get(reverse("invitation_list")).content.decode()

    assert "Apollo" in content
    assert "Gemini" not in content
    assert "Mercury" not in content


def test_invitation_list_requires_sign_in(client):
    assert client.get(reverse("invitation_list")).url.startswith(reverse("login"))


def test_accept_makes_member_and_redirects_to_project(client, make_project, make_user):
    project, bob = make_project(), make_user("bob")
    invitation = invite(project, bob)
    client.force_login(bob)

    response = client.post(reverse("invitation_accept", args=[invitation.pk]))

    assert response.url == reverse("project_detail", args=[project.pk])
    assert client.get(reverse("project_members", args=[project.pk])).status_code == 200


def test_accept_of_other_users_invitation_is_not_found(client, make_project, make_user, post_error):
    invitation = invite(make_project(), make_user("bob"))
    client.force_login(make_user("carol"))

    response = client.post(reverse("invitation_accept", args=[invitation.pk]))

    assert post_error(response) == (reverse("project_list"), [NOT_FOUND])
    invitation.refresh_from_db()
    assert invitation.accepted_at is None


def test_accept_of_revoked_invitation_shows_error(client, make_project, make_user):
    project, bob = make_project(), make_user("bob")
    invitation = invite(project, bob)
    invitation.revoked_at = timezone.now()
    invitation.save()
    client.force_login(bob)

    response = client.post(reverse("invitation_accept", args=[invitation.pk]), follow=True)

    assert "no longer valid" in response.content.decode()
    assert not project.memberships.filter(user=bob).exists()


def test_accept_requires_post(client, make_project, make_user):
    bob = make_user("bob")
    invitation = invite(make_project(), bob)
    client.force_login(bob)

    assert client.get(reverse("invitation_accept", args=[invitation.pk])).status_code == 405
