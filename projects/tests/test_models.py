from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.utils import timezone

from projects.models import ProjectMembership

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("status", "removed_at"),
    [("active", timezone.now()), ("removed", None)],
    ids=["active-with-removed_at", "removed-without-removed_at"],
)
def test_membership_status_must_match_removed_at(make_project, make_user, status, removed_at):
    with pytest.raises(IntegrityError):
        ProjectMembership.objects.create(
            project=make_project(),
            user=make_user("bob"),
            number=2,
            status=status,
            activated_at=timezone.now(),
            removed_at=removed_at,
        )


def test_member_number_is_unique_in_project(make_project, make_user):
    project = make_project()  # the owner has number 1

    with pytest.raises(IntegrityError):
        ProjectMembership.objects.create(
            project=project,
            user=make_user("bob"),
            number=1,
            status="active",
            activated_at=timezone.now(),
        )


# --- ProjectInvitation ---


def make_invitation(project, user, **fields):
    from projects.models import ProjectInvitation

    return ProjectInvitation.objects.create(
        project=project,
        user=user,
        invited_by=project.owner,
        expires_at=fields.pop("expires_at", timezone.now() + timedelta(days=3)),
        **fields,
    )


def test_only_one_open_invitation_per_project_and_user(make_project, make_user):
    project, bob = make_project(), make_user("bob")
    make_invitation(project, bob)

    with pytest.raises(IntegrityError):
        make_invitation(project, bob)


def test_closed_invitation_allows_a_new_one(make_project, make_user):
    project, bob = make_project(), make_user("bob")
    make_invitation(project, bob, revoked_at=timezone.now())

    make_invitation(project, bob)


def test_invitation_cannot_be_accepted_and_revoked(make_project, make_user):
    with pytest.raises(IntegrityError):
        make_invitation(
            make_project(), make_user("bob"), accepted_at=timezone.now(), revoked_at=timezone.now()
        )


@pytest.mark.parametrize(
    ("fields", "pending"),
    [
        ({}, True),
        ({"expires_at": timezone.now() - timedelta(seconds=1)}, False),
        ({"accepted_at": timezone.now()}, False),
        ({"revoked_at": timezone.now()}, False),
    ],
    ids=["open", "expired", "accepted", "revoked"],
)
def test_invitation_is_pending(make_project, make_user, fields, pending):
    invitation = make_invitation(make_project(), make_user("bob"), **fields)

    assert invitation.is_pending is pending
