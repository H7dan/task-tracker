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
            status=status,
            activated_at=timezone.now(),
            removed_at=removed_at,
        )
