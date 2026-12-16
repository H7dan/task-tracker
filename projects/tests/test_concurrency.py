"""Races between real transactions: each thread gets its own database connection.

transaction=True makes pytest-django commit to the test database instead of wrapping
the test in one rolled-back transaction, so the threads can see each other's rows.
"""

import threading
import time

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from projects import services
from projects.models import MembershipRole

Role = MembershipRole.Role

pytestmark = pytest.mark.django_db(transaction=True)


def run_together(func, times):
    """Start func in several threads at once and return what each returned or raised."""
    barrier = threading.Barrier(times)
    results = []

    def worker():
        # Connect before the barrier: opening a connection is slow enough to let
        # one thread finish before the other starts.
        connection.ensure_connection()
        barrier.wait()
        try:
            results.append(func())
        except Exception as e:  # noqa: BLE001 - the test inspects whatever was raised
            results.append(e)
        finally:
            # Each thread opened its own connection; close it so the test database can be dropped.
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def test_invitation_accepted_twice_at_once_creates_one_membership(
    make_project, make_user, monkeypatch
):
    project, bob = make_project(), make_user("bob")
    # Widen the race window: the pause runs after the pending check and before the
    # membership is created. Without the lock both threads would pass the check.
    real_check = services.ensure_project_writable

    def slow_check(project):
        time.sleep(0.3)
        real_check(project)

    monkeypatch.setattr(services, "ensure_project_writable", slow_check)
    invitation = services.invite_member(
        actor=project.owner, project=project, account_code=bob.account_code
    )

    results = run_together(lambda: services.accept_invitation(actor=bob, invitation=invitation), 2)

    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 1
    # The lock makes the second call wait and fail the pending check, not hit the
    # unique constraint with an IntegrityError.
    assert isinstance(errors[0], ValidationError)
    assert project.memberships.filter(user=bob).count() == 1


def test_users_joining_at_once_get_different_member_numbers(make_project, make_user, monkeypatch):
    project = make_project()
    # Widen the race window between reading the largest number and saving the new one.
    real_next = services.next_member_number

    def slow_next(project):
        number = real_next(project)
        time.sleep(0.3)
        return number

    monkeypatch.setattr(services, "next_member_number", slow_next)
    pending = [
        services.invite_member(actor=project.owner, project=project, account_code=u.account_code)
        for u in (make_user("bob"), make_user("carol"))
    ]

    def accept_one():
        invitation = pending.pop()  # list.pop() is atomic, so each thread gets its own
        return services.accept_invitation(actor=invitation.user, invitation=invitation)

    results = run_together(accept_one, 2)

    assert sorted(m.number for m in results) == [2, 3]


@pytest.mark.parametrize(
    "end_admin",
    [
        lambda owner, membership: services.remove_member(actor=owner, membership=membership),
        lambda owner, membership: services.revoke_role(
            actor=owner, membership=membership, role=Role.PROJECT_ADMIN
        ),
    ],
    ids=["removal", "role_revocation"],
)
def test_transfer_during_admin_loss_keeps_an_owner_who_is_an_admin(
    make_project, make_user, add_member, monkeypatch, end_admin
):
    project = make_project()
    owner = project.owner
    membership = add_member(project, make_user("bob"), Role.PROJECT_ADMIN)
    # Widen both windows: transfer pauses after its admin check, the admin loss after its
    # owner check. Without a shared lock each passes its check and both commit.
    real_has_role, real_release = services.has_role, services.release_member_tasks

    def slow_has_role(*args):
        result = real_has_role(*args)
        time.sleep(0.3)
        return result

    def slow_release(**kwargs):
        time.sleep(0.3)
        return real_release(**kwargs)

    monkeypatch.setattr(services, "has_role", slow_has_role)
    monkeypatch.setattr(services, "release_member_tasks", slow_release)
    calls = iter(
        [
            lambda: services.transfer_ownership(
                actor=owner, project=project, new_owner=membership.user
            ),
            lambda: end_admin(owner, membership),
        ]
    )

    run_together(lambda: next(calls)(), 2)

    project.refresh_from_db()
    assert real_has_role(project.owner, project, Role.PROJECT_ADMIN)
