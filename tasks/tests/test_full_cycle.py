"""A team runs a task from draft to closure through the pages, one role at a time.

This is the "Done when" of Phase 1 as a test: every request goes through URLs, views,
forms, and services, and each person finds the task in the list tab they would use.
"""

import pytest
from django.urls import reverse

from tasks.models import Task

Status = Task.Status

pytestmark = pytest.mark.django_db


def test_task_runs_from_draft_to_closure_through_the_pages(client, team):
    project = team.project

    def act_as(user):
        client.force_login(user)

    def tab(name):
        """Titles listed in a task list tab for the signed-in user."""
        response = client.get(reverse("task_list", args=[project.pk]), {"filter": name})
        return [task.title for task in response.context["page"]]

    def move(to_status, **fields):
        url = reverse("task_transition", args=[project.pk, task.pk, to_status])
        response = client.post(url, {"comment": "Done", "developer": "", "tester": "", **fields})
        assert response.status_code == 302, response.context["form"].errors
        task.refresh_from_db()
        assert task.status == to_status

    def claim():
        client.post(reverse("task_claim", args=[project.pk, task.pk]))
        task.refresh_from_db()

    # Task creator: creates a draft, names it, and finalizes it into the development pool.
    act_as(team.creator)
    response = client.post(reverse("task_create", args=[project.pk]))
    task = Task.objects.get()
    assert response.url == reverse("task_edit", args=[project.pk, task.pk])
    client.post(
        reverse("task_edit", args=[project.pk, task.pk]),
        {"title": "Login page", "description": "", "priority": "high", "due_date": ""},
    )
    assert tab("my") == ["Login page"]
    move(Status.TODO)

    # Developer: finds it in the development pool, claims it, and submits it for testing.
    act_as(team.dev)
    assert tab("development_pool") == ["Login page"]
    claim()
    assert task.assignee == team.dev
    move(Status.IN_PROGRESS)
    move(Status.READY_FOR_TESTING)

    # Tester: finds it in the testing pool, claims it, and sends it back for rework.
    act_as(team.tester)
    assert tab("testing_pool") == ["Login page"]
    claim()
    move(Status.TESTING)
    move(Status.REWORK, comment="Button does nothing")
    assert (task.assignee, task.tester) == (team.dev, team.tester)

    # Developer: fixes it; it returns straight to the same tester.
    act_as(team.dev)
    assert tab("my") == ["Login page"]
    move(Status.IN_PROGRESS)
    move(Status.READY_FOR_TESTING)
    assert task.assignee == team.tester

    # Tester: passes it.
    act_as(team.tester)
    move(Status.TESTING)
    move(Status.PRODUCTION)

    # Manager: archives it.
    act_as(team.manager)
    move(Status.CLOSED)
    assert tab("completed") == ["Login page"]
    assert (task.assignee, task.developer, task.tester) == (None, team.dev, team.tester)

    # Observer: reads the task and its whole history, but has no actions.
    act_as(team.observer)
    response = client.get(reverse("task_detail", args=[project.pk, task.pk]))
    assert len(response.context["history"]) == 10
    assert response.context["dialogs"] == []
