"""Task emails: assigned, returned to rework, ready for testing (step 4.2)."""

import pytest
from django.utils import timezone

from accounts.models import User
from notifications.models import OutgoingEmail
from projects.models import MembershipRole
from tasks import services
from tasks.models import Task

Kind = OutgoingEmail.Kind
Role = MembershipRole.Role
Status = Task.Status

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def verified_team(team):
    """Every member gets a verified address, so only the services decide who is emailed."""
    # The team's own objects, because services get them as arguments.
    for user in (value for value in vars(team).values() if isinstance(value, User)):
        user.email, user.email_verified_at = f"{user.username}@example.com", timezone.now()
        user.save()


def queued():
    return [(e.user.username, e.kind) for e in OutgoingEmail.objects.select_related("user")]


def transition(task, actor, to_status, comment="Done", **kwargs):
    return services.transition_task_status(
        actor=actor, task=task, to_status=to_status, comment=comment, **kwargs
    )


# --- task_assigned ---


def test_finalized_draft_emails_the_developer(team, task_in):
    task = task_in(Status.DRAFT, assignee=team.creator)

    transition(task, team.creator, Status.TODO, developer=team.dev, tester=team.tester)

    assert queued() == [("dev", Kind.TASK_ASSIGNED)]
    email = OutgoingEmail.objects.get()
    assert email.subject == f"Task #{task.pk} assigned to you — Apollo"
    assert f"assigned you Task #{task.pk} in Apollo." in email.text_body
    assert "Status: To do." in email.text_body
    assert f"http://127.0.0.1:8000/projects/{task.project_id}/tasks/{task.pk}/" in email.text_body


def test_draft_sent_to_the_pool_emails_nobody(team, task_in):
    task = task_in(Status.DRAFT, assignee=team.creator)

    transition(task, team.creator, Status.TODO, developer=None)

    assert queued() == []


@pytest.mark.parametrize(
    ("status", "old", "new"),
    [(Status.TODO, "dev", "dev2"), (Status.READY_FOR_TESTING, "tester", "tester2")],
)
def test_manager_assignment_emails_the_new_assignee(team, task_in, status, old, new):
    old, new = getattr(team, old), getattr(team, new)
    testing = status == Status.READY_FOR_TESTING
    task = task_in(status, assignee=old, developer=team.dev, tester=old if testing else None)

    services.set_assignee(actor=team.manager, task=task, user=new)

    assert queued() == [(new.username, Kind.TASK_ASSIGNED)]


def test_assigning_oneself_sends_nothing(team, task_in):
    team.manager_membership.roles.create(role=Role.DEVELOPER)
    task = task_in(Status.TODO, assignee=team.dev, developer=team.dev)

    services.set_assignee(actor=team.manager, task=task, user=team.manager)

    assert queued() == []


def test_pool_claim_tester_and_release_send_nothing(team, task_in):
    pooled = task_in(Status.TODO)
    services.set_assignee(
        actor=team.manager,
        task=task_in(Status.TODO, assignee=team.dev, developer=team.dev),
        user=None,
    )
    services.claim_task(actor=team.dev2, task=pooled)
    services.set_tester(actor=team.manager, task=pooled, tester=team.tester)
    services.release_member_tasks(
        actor=team.admin, membership=team.dev2_membership, cause="removed"
    )

    assert queued() == []


# --- rework ---


def test_tester_returning_the_task_emails_the_developer_with_the_comment(team, task_in):
    task = task_in(Status.TESTING, assignee=team.tester, developer=team.dev, tester=team.tester)

    transition(task, team.tester, Status.REWORK, comment="Fails on <Safari>\nSecond line")

    assert queued() == [("dev", Kind.REWORK)]
    email = OutgoingEmail.objects.get()
    assert email.subject == f"Task #{task.pk} returned to rework — Apollo"
    assert "Fails on <Safari>\nSecond line" in email.text_body
    assert "Fails on &lt;Safari&gt;<br>Second line" in email.html_body


def test_production_reopened_emails_the_developer(team, task_in):
    task = task_in(Status.PRODUCTION, developer=team.dev, tester=team.tester)

    transition(task, team.manager, Status.REWORK)

    assert queued() == [("dev", Kind.REWORK)]


def test_rework_into_the_pool_emails_nobody(team, task_in):
    task = task_in(Status.TESTING, assignee=team.tester, developer=team.dev, tester=team.tester)
    team.dev_membership.roles.all().delete()

    transition(task, team.tester, Status.REWORK)

    assert queued() == []


# --- testing ---


def test_submitted_task_emails_the_tester_with_the_comment(team, task_in):
    task = task_in(Status.IN_PROGRESS, assignee=team.dev, developer=team.dev, tester=team.tester)

    transition(task, team.dev, Status.READY_FOR_TESTING, comment="Please check login")

    assert queued() == [("tester", Kind.TESTING)]
    email = OutgoingEmail.objects.get()
    assert email.subject == f"Task #{task.pk} is ready for testing — Apollo"
    assert "sent Task" in email.text_body
    assert "Please check login" in email.text_body


def test_submitted_task_without_a_tester_emails_nobody(team, task_in):
    task = task_in(Status.IN_PROGRESS, assignee=team.dev, developer=team.dev)

    transition(task, team.dev, Status.READY_FOR_TESTING)

    assert queued() == []
