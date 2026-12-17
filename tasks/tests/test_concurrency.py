import time

import pytest
from django.core.exceptions import ValidationError

from audit.models import AuditEvent
from projects import services as project_services
from projects.models import MembershipRole
from projects.tests.test_concurrency import events_after, run_together, write_during
from tasks import services
from tasks.models import Task

pytestmark = pytest.mark.django_db(transaction=True)

Role = MembershipRole.Role
EventType = AuditEvent.EventType


def test_draft_claimed_twice_at_once_gets_one_assignee(
    make_project, make_user, add_member, monkeypatch
):
    project = make_project()
    task = services.create_task(actor=project.owner, project=project)
    Task.objects.filter(pk=task.pk).update(assignee=None)
    claimers = [make_user("bob"), make_user("carol")]
    for user in claimers:
        add_member(project, user, MembershipRole.Role.TASK_CREATOR)
    # Widen the race window: the pause runs after the pool check and before the write.
    real_check = services.ensure_project_writable

    def slow_check(project):
        time.sleep(0.3)
        real_check(project)

    monkeypatch.setattr(services, "ensure_project_writable", slow_check)
    actors = iter(claimers)

    results = run_together(lambda: services.claim_task(actor=next(actors), task=task), 2)

    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 1
    assert isinstance(errors[0], ValidationError)
    task.refresh_from_db()
    assert task.assignee in claimers
    assert AuditEvent.objects.filter(event_type=AuditEvent.EventType.TASK_ASSIGNED).count() == 1


def test_same_transition_twice_at_once_happens_once(
    make_project, make_user, add_member, monkeypatch
):
    project = make_project()
    dev = make_user("dev")
    add_member(project, dev, MembershipRole.Role.DEVELOPER)
    task = Task.objects.create(
        project=project, created_by=project.owner, status="todo", assignee=dev, developer=dev
    )
    # A double click: the second request waits for the lock, then sees In progress.
    real_check = services.ensure_project_writable

    def slow_check(project):
        time.sleep(0.3)
        real_check(project)

    monkeypatch.setattr(services, "ensure_project_writable", slow_check)

    results = run_together(
        lambda: services.transition_task_status(
            actor=dev, task=task, to_status="in_progress", comment="Work started"
        ),
        2,
    )

    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 1
    assert isinstance(errors[0], ValidationError)
    assert (
        AuditEvent.objects.filter(event_type=AuditEvent.EventType.TASK_STATUS_CHANGED).count() == 1
    )


def race(monkeypatch, task_call, membership_call):
    """Run a task service and a membership change together.

    Every task write pauses first: after the task service's checks and before its write
    is the widest window for a release that misses the task.
    """
    real_save = Task.save

    def slow_save(self, *args, **kwargs):
        time.sleep(0.3)
        real_save(self, *args, **kwargs)

    monkeypatch.setattr(Task, "save", slow_save)
    calls = iter([task_call, membership_call])
    run_together(lambda: next(calls)(), 2)


@pytest.fixture
def dev_in(make_project, make_user, add_member):
    """A project with a developer who is about to be removed."""
    project = make_project()
    membership = add_member(project, make_user("dev"), Role.DEVELOPER)
    return project, membership


def test_claim_during_removal_leaves_no_task_on_the_removed_member(dev_in, monkeypatch):
    project, membership = dev_in
    task = Task.objects.create(project=project, created_by=project.owner, status="todo")

    race(
        monkeypatch,
        lambda: services.claim_task(actor=membership.user, task=task),
        lambda: project_services.remove_member(actor=project.owner, membership=membership),
    )

    task.refresh_from_db()
    assert task.assignee is None


def test_assignment_during_removal_leaves_no_task_on_the_removed_member(dev_in, monkeypatch):
    project, membership = dev_in
    task = Task.objects.create(project=project, created_by=project.owner, status="todo")

    race(
        monkeypatch,
        lambda: services.set_assignee(actor=project.owner, task=task, user=membership.user),
        lambda: project_services.remove_member(actor=project.owner, membership=membership),
    )

    task.refresh_from_db()
    assert task.assignee is None


def test_finalize_during_removal_leaves_no_developer(dev_in, monkeypatch):
    project, membership = dev_in
    task = services.create_task(actor=project.owner, project=project)

    race(
        monkeypatch,
        lambda: services.transition_task_status(
            actor=project.owner,
            task=task,
            to_status="todo",
            comment="Ready",
            developer=membership.user,
        ),
        lambda: project_services.remove_member(actor=project.owner, membership=membership),
    )

    task.refresh_from_db()
    # Either order is valid: the removal released the task in To do, or it went first and
    # the finalization was refused, leaving the draft with its creator.
    assert membership.user not in (task.assignee, task.developer)


def test_reopen_during_role_revocation_leaves_no_draft_on_the_member(
    make_project, make_user, add_member, monkeypatch
):
    project = make_project()
    creator = add_member(project, make_user("creator"), Role.TASK_CREATOR)
    task = Task.objects.create(project=project, created_by=creator.user, status="closed")

    race(
        monkeypatch,
        lambda: services.transition_task_status(
            actor=creator.user, task=task, to_status="draft", comment="Reopen"
        ),
        lambda: project_services.revoke_role(
            actor=project.owner, membership=creator, role=Role.TASK_CREATOR
        ),
    )

    task.refresh_from_db()
    assert task.assignee is None


@pytest.fixture
def scene(team, task_in):
    """The team with a draft of the creator and an unassigned To do created by the creator."""
    team.draft = task_in("draft", assignee=team.creator)
    team.todo = task_in("todo")
    return team


TASK_WRITES = {
    "create_task": lambda s: services.create_task(actor=s.creator, project=s.project),
    "update_task": lambda s: services.update_task(actor=s.creator, task=s.todo, title="New"),
    "claim_task": lambda s: services.claim_task(actor=s.dev, task=s.todo),
    "set_assignee": lambda s: services.set_assignee(actor=s.manager, task=s.todo, user=s.dev),
    "set_tester": lambda s: services.set_tester(actor=s.manager, task=s.todo, tester=s.tester),
    "transition_task_status": lambda s: services.transition_task_status(
        actor=s.creator, task=s.draft, to_status="todo", comment="Ready"
    ),
}


@pytest.mark.parametrize("write", TASK_WRITES.values(), ids=TASK_WRITES.keys())
def test_task_write_during_project_closing_lands_before_it(scene, monkeypatch, write):
    write_during(
        monkeypatch,
        services,
        lambda: write(scene),
        lambda: project_services.close_project(actor=scene.owner, project=scene.project),
    )

    assert events_after(EventType.PROJECT_CLOSED) == []


# Writes by the task creator who is being removed at the same moment. update_task edits
# a task the creator made but is not assigned to, so the release does not lock it.
CREATOR_WRITES = {key: TASK_WRITES[key] for key in ("create_task", "update_task")}


@pytest.mark.parametrize("write", CREATOR_WRITES.values(), ids=CREATOR_WRITES.keys())
def test_creator_write_during_their_removal_lands_before_it(scene, monkeypatch, write):
    write_during(
        monkeypatch,
        services,
        lambda: write(scene),
        lambda: project_services.remove_member(
            actor=scene.owner, membership=scene.creator_membership
        ),
    )

    # A draft created first was released by the removal; nothing came after it.
    assert events_after(EventType.MEMBERSHIP_REMOVED) == []
    assert not Task.objects.filter(assignee=scene.creator).exists()
