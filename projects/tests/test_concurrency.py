"""Races between real transactions: each thread gets its own database connection.

transaction=True makes pytest-django commit to the test database instead of wrapping
the test in one rolled-back transaction, so the threads can see each other's rows.
"""

import threading
import time
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from audit.models import AuditEvent
from projects import services
from projects.models import MembershipRole

Role = MembershipRole.Role
EventType = AuditEvent.EventType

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


def write_during(monkeypatch, module, write, project_change):
    """Run a write and, a moment later, a project change such as closing or a removal.

    The write pauses in its closed-project check, after its permission checks: the widest
    window for the project change to commit unnoticed. Only the first call pauses, so the
    project change, which may run the same check, is not slowed.
    """
    real_check = module.ensure_project_writable
    paused = threading.Event()

    def slow_check(project):
        if not paused.is_set():
            paused.set()
            time.sleep(0.3)
        real_check(project)

    monkeypatch.setattr(module, "ensure_project_writable", slow_check)

    def delayed_change():
        time.sleep(0.1)
        return project_change()

    calls = iter([write, delayed_change])
    return run_together(lambda: next(calls)(), 2)


def events_after(event_type):
    """Event types recorded after event_type, or [] when it was not recorded.

    Writes to one project run one at a time, so insert order is commit order.
    """
    events = list(AuditEvent.objects.order_by("pk").values_list("event_type", flat=True))
    return events[events.index(event_type) + 1 :] if event_type in events else []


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


@pytest.fixture
def scene(make_project, make_user, add_member):
    """A project with an administrator, a developer, and a pending invitation."""
    project = make_project()
    owner = project.owner
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN)
    dev = add_member(project, make_user("dev"), Role.DEVELOPER)
    bob, carol = make_user("bob"), make_user("carol")
    invitation = services.invite_member(actor=owner, project=project, account_code=bob.account_code)
    return SimpleNamespace(
        project=project,
        owner=owner,
        admin=admin,
        dev=dev,
        bob=bob,
        carol=carol,
        invitation=invitation,
    )


PROJECT_WRITES = {
    "update_project": lambda s: services.update_project(
        actor=s.owner, project=s.project, name="Renamed", description=""
    ),
    "invite_member": lambda s: services.invite_member(
        actor=s.owner, project=s.project, account_code=s.carol.account_code
    ),
    "revoke_invitation": lambda s: services.revoke_invitation(
        actor=s.owner, invitation=s.invitation
    ),
    "accept_invitation": lambda s: services.accept_invitation(actor=s.bob, invitation=s.invitation),
    "assign_role": lambda s: services.assign_role(
        actor=s.owner, membership=s.dev, role=Role.TESTER
    ),
    "revoke_role": lambda s: services.revoke_role(
        actor=s.owner, membership=s.dev, role=Role.DEVELOPER
    ),
    "remove_member": lambda s: services.remove_member(actor=s.owner, membership=s.dev),
    "leave_project": lambda s: services.leave_project(actor=s.dev.user, project=s.project),
    "transfer_ownership": lambda s: services.transfer_ownership(
        actor=s.owner, project=s.project, new_owner=s.admin.user
    ),
}


@pytest.mark.parametrize("write", PROJECT_WRITES.values(), ids=PROJECT_WRITES.keys())
def test_project_write_during_closing_lands_before_it(scene, monkeypatch, write):
    write_during(
        monkeypatch,
        services,
        lambda: write(scene),
        lambda: services.close_project(actor=scene.owner, project=scene.project),
    )

    # The write committed first, or the closed project rejected it. Closing itself may fail:
    # after a transfer the former owner cannot close.
    assert events_after(EventType.PROJECT_CLOSED) == []


# Writes by the administrator who is being removed at the same moment.
ADMIN_WRITES = {
    "invite_member": lambda s: services.invite_member(
        actor=s.admin.user, project=s.project, account_code=s.carol.account_code
    ),
    "revoke_invitation": lambda s: services.revoke_invitation(
        actor=s.admin.user, invitation=s.invitation
    ),
    "assign_role": lambda s: services.assign_role(
        actor=s.admin.user, membership=s.dev, role=Role.TESTER
    ),
}


@pytest.mark.parametrize("write", ADMIN_WRITES.values(), ids=ADMIN_WRITES.keys())
def test_admin_write_during_their_removal_lands_before_it(scene, monkeypatch, write):
    write_during(
        monkeypatch,
        services,
        lambda: write(scene),
        lambda: services.remove_member(actor=scene.owner, membership=scene.admin),
    )

    # The write committed first, or the removed admin was refused.
    assert events_after(EventType.MEMBERSHIP_REMOVED) == []
