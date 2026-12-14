import time

import pytest
from django.core.exceptions import ValidationError

from audit.models import AuditEvent
from projects.models import MembershipRole
from projects.tests.test_concurrency import run_together
from tasks import services
from tasks.models import Task

pytestmark = pytest.mark.django_db(transaction=True)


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
