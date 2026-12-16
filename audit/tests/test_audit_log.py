"""Who sees which project audit events, and the audit log page (step 1.8)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from audit.models import AuditEvent
from audit.selectors import project_events_visible_to
from audit.services import record_event
from projects.models import MembershipRole
from tasks.models import Task

EventType = AuditEvent.EventType
Role = MembershipRole.Role

pytestmark = pytest.mark.django_db


@pytest.fixture
def log(make_project, make_user, add_member):
    """A project with an administrator (the owner), two members, and three kinds of events."""
    project = make_project()
    bob, carol = make_user("bob"), make_user("carol")
    bob_membership = add_member(project, bob, Role.DEVELOPER)
    carol_membership = add_member(project, carol, Role.TESTER)
    task = Task.objects.create(project=project, created_by=project.owner, assignee=project.owner)
    events = {
        "task": record_event(EventType.TASK_CREATED, project, project.owner, task, task=task),
        "bob_role": record_event(
            EventType.ROLE_ASSIGNED,
            project,
            project.owner,
            bob_membership,
            affected_user=bob,
            changes={"role": "developer"},
        ),
        "carol_role": record_event(
            EventType.ROLE_ASSIGNED,
            project,
            project.owner,
            carol_membership,
            affected_user=carol,
            changes={"role": "tester"},
        ),
    }
    return project, bob, bob_membership, task, events


def test_administrator_sees_every_event(log):
    project, *_ = log

    visible = project_events_visible_to(project.owner, project)

    assert set(visible) == set(AuditEvent.objects.filter(project=project))


def test_member_sees_task_events_and_events_about_them(log):
    project, bob, _, _, events = log

    visible = set(project_events_visible_to(bob, project))

    assert visible == {events["task"], events["bob_role"]}


def test_non_member_sees_nothing(log, make_user):
    project, *_ = log

    assert not project_events_visible_to(make_user("eve"), project).exists()


def test_removed_member_sees_nothing(log):
    project, bob, bob_membership, *_ = log
    bob_membership.status = "removed"
    bob_membership.removed_at = timezone.now()
    bob_membership.save()

    assert not project_events_visible_to(bob, project).exists()


def test_events_of_other_projects_are_not_shown(log, make_project):
    project, *_ = log
    other = make_project(owner=project.owner, name="Other")

    visible = project_events_visible_to(project.owner, project)

    assert not visible.filter(project=other).exists()


def test_newest_event_comes_first(log):
    project, *_ = log

    visible = list(project_events_visible_to(project.owner, project))

    assert visible == sorted(visible, key=lambda e: (e.created_at, e.pk), reverse=True)


# --- the page ---


def audit_url(project):
    return reverse("audit_log", args=[project.pk])


def test_page_shows_visible_events_with_task_link(client, log):
    project, bob, _, task, _ = log
    client.force_login(bob)

    response = client.get(audit_url(project))

    assert len(response.context["page"].object_list) == 2
    content = response.content.decode()
    assert reverse("task_detail", args=[project.pk, task.pk]) in content
    assert "the Developer role" in content
    assert "the Tester role" not in content  # carol's role event is not bob's business


def test_non_member_gets_404(client, log, make_user):
    project, *_ = log
    client.force_login(make_user("eve"))

    assert client.get(audit_url(project)).status_code == 404


def test_page_is_paginated_by_50(client, log):
    project, _, bob_membership, *_ = log
    for _ in range(50):
        record_event(EventType.ROLE_REVOKED, project, project.owner, bob_membership)
    client.force_login(project.owner)

    response = client.get(audit_url(project), {"page": 2})

    assert len(response.context["page"].object_list) == AuditEvent.objects.count() - 50


def test_project_pages_link_to_the_audit_log(client, log):
    project, bob, *_ = log
    client.force_login(bob)

    for name in ["task_list", "project_members"]:
        content = client.get(reverse(name, args=[project.pk])).content.decode()
        assert audit_url(project) in content
