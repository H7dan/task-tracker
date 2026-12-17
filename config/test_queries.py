"""N+1 checks for every page that lists rows: the number of database queries must not grow
with the number of rows. Each test counts the queries of a page, adds more of every kind of
row the page shows, and counts again. Comparing two counts instead of fixing a number keeps
the tests valid when a page gains a query that does not depend on the rows."""

from itertools import count
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from comments.services import add_comment
from comments.tests.files import upload
from projects.models import MembershipRole
from projects.services import invite_member, remove_member
from tasks.models import Task
from tasks.selectors import FILTERS
from tasks.services import create_task, transition_task_status

Role = MembershipRole.Role
Status = Task.Status


@pytest.fixture
def site(make_project, make_user, add_member):
    """A project whose owner looks at every page, and a task in development with its team."""
    project = make_project()
    owner = project.owner
    dev = make_user("dev")
    add_member(project, dev, Role.DEVELOPER)
    tester = make_user("tester")
    add_member(project, tester, Role.TESTER)
    task = create_task(actor=owner, project=project)
    transition_task_status(owner, task, Status.TODO, "Go", developer=dev, tester=tester)
    transition_task_status(dev, task, Status.IN_PROGRESS, "Started")
    return SimpleNamespace(project=project, owner=owner, dev=dev, tester=tester, task=task)


@pytest.fixture
def add_rows(site, make_project, make_user, add_member):
    """add_rows(n): n more rows of every kind the list pages show."""
    numbers = count(1)

    def add(n):
        for _ in range(n):
            k = next(numbers)
            # Members page: a named member who stays and one who is removed below.
            stays = make_user(f"stays{k}", first_name=f"Name{k}")
            add_member(site.project, stays, Role.DEVELOPER, Role.TESTER)
            leaves = make_user(f"leaves{k}")
            leaving = add_member(site.project, leaves, Role.TASK_CREATOR, Role.DEVELOPER)
            # Project list and pending invitations of the viewer.
            add_member(make_project(make_user(f"other{k}"), name=f"Other {k}"), site.owner)
            host = make_project(make_user(f"host{k}"), name=f"Host {k}")
            invite_member(actor=host.owner, project=host, account_code=site.owner.account_code)
            # Task list: the viewer's draft, a task in development, and tasks released
            # to the draft and development pools with their release markers.
            create_task(actor=site.owner, project=site.project)
            todo = create_task(actor=site.owner, project=site.project)
            transition_task_status(site.owner, todo, Status.TODO, "Go", developer=stays)
            create_task(actor=leaves, project=site.project)
            released = create_task(actor=site.owner, project=site.project)
            transition_task_status(site.owner, released, Status.TODO, "Go", developer=leaves)
            # Task page: comments with files and one more round of the status history.
            add_comment(actor=stays, task=site.task, body="Hi", files=[upload()])
            add_comment(actor=leaves, task=site.task, body="Bye", files=[upload()])
            for actor, status in [
                (site.dev, Status.READY_FOR_TESTING),
                (site.tester, Status.TESTING),
                (site.tester, Status.REWORK),
                (site.dev, Status.IN_PROGRESS),
            ]:
                transition_task_status(actor, site.task, status, "Next")
            # Audit log: removal and release events of every kind above.
            remove_member(actor=site.owner, membership=leaving)

    return add


def queries(client, url):
    with CaptureQueriesContext(connection) as captured:
        response = client.get(url)
    assert response.status_code == 200
    return len(captured)


def pages():
    """(id, URL builder) for every page with a list of rows."""
    yield "project_list", lambda s: reverse("project_list")
    yield "invitation_list", lambda s: reverse("invitation_list")
    yield "project_members", lambda s: reverse("project_members", args=[s.project.pk])
    for name in FILTERS:
        yield (
            f"task_list_{name}",
            lambda s, name=name: reverse("task_list", args=[s.project.pk]) + f"?filter={name}",
        )
    yield "task_detail", lambda s: reverse("task_detail", args=[s.project.pk, s.task.pk])
    yield "audit_log", lambda s: reverse("audit_log", args=[s.project.pk])


@pytest.mark.parametrize("url", [url for _, url in pages()], ids=[name for name, _ in pages()])
def test_queries_do_not_grow_with_rows(client, site, add_rows, url):
    client.force_login(site.owner)
    add_rows(1)
    few = queries(client, url(site))

    add_rows(3)
    many = queries(client, url(site))

    assert many == few
