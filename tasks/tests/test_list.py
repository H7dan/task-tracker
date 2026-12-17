"""Task list filters, sorting, and the release marker in pool tabs (step 1.8)."""

import datetime
import html

import pytest
from django.urls import reverse
from django.utils import timezone

from projects import services as project_services
from tasks.models import Task
from tasks.selectors import (
    DEFAULT_FILTER,
    DEFAULT_SORT,
    filter_tasks,
    project_tasks,
    release_marker,
    sort_tasks,
    with_release_marker,
)

Status = Task.Status

pytestmark = pytest.mark.django_db


def names(tasks):
    return [task.title for task in tasks]


# --- filters ---


@pytest.fixture
def board(team, task_in):
    """One task per filter case; titles name the case."""
    cases = {
        "draft_mine": (Status.DRAFT, team.creator, None, None),
        "draft_pool": (Status.DRAFT, None, None, None),
        "todo_pool": (Status.TODO, None, None, None),
        "rework_pool": (Status.REWORK, None, None, team.tester),
        "in_progress": (Status.IN_PROGRESS, team.dev, team.dev, team.tester),
        "testing_pool": (Status.READY_FOR_TESTING, None, team.dev, None),
        "production": (Status.PRODUCTION, None, team.dev, team.tester),
        "closed": (Status.CLOSED, None, None, None),
    }
    for title, (status, assignee, developer, tester) in cases.items():
        task = task_in(status, assignee, developer, tester)
        task.title = title
        task.save()
    return team


@pytest.mark.parametrize(
    ("name", "actor", "expected"),
    [
        ("my", "creator", {"draft_mine"}),
        # Developer or tester of an active task counts, even when not the assignee.
        ("my", "dev", {"in_progress", "testing_pool"}),
        ("my", "tester", {"rework_pool", "in_progress"}),
        ("draft_pool", "dev", {"draft_pool"}),
        ("development_pool", "dev", {"todo_pool", "rework_pool"}),
        ("testing_pool", "dev", {"testing_pool"}),
        ("completed", "dev", {"production", "closed"}),
    ],
)
def test_filter_selects_its_tasks(board, name, actor, expected):
    user = getattr(board, actor)
    tasks = filter_tasks(project_tasks(user, board.project), user, name)

    assert set(names(tasks)) == expected


def test_all_filter_lists_every_task(board):
    tasks = filter_tasks(project_tasks(board.dev, board.project), board.dev, "all")

    assert tasks.count() == 8


def test_filter_never_grants_access(board, make_user):
    outsider = make_user("eve")

    tasks = filter_tasks(project_tasks(outsider, board.project), outsider, "all")

    assert not tasks.exists()


# --- sorting ---


@pytest.fixture
def sortable(team, task_in):
    """Three tasks whose values differ in every sortable column."""
    now = timezone.now()
    jan = datetime.date(2027, 1, 1)
    # title, status, priority, assignee, due date, hours since assigned_at
    rows = [
        ("b", Status.REWORK, "low", None, jan + datetime.timedelta(days=1), 0),
        ("", Status.DRAFT, "critical", team.creator, None, 2),
        ("a", Status.TESTING, "high", team.tester, jan, 1),
    ]
    tasks = []
    for title, status, priority, assignee, due_date, hours in rows:
        developer = team.dev if status == Status.TESTING else None
        tester = team.tester if status in {Status.TESTING, Status.REWORK} else None
        task = task_in(status, assignee, developer, tester)
        task.title, task.priority, task.due_date = title, priority, due_date
        task.assigned_at = now - datetime.timedelta(hours=hours)
        task.save()
        tasks.append(task)
    team.creator.first_name, team.tester.first_name = "Zoe", "Adam"
    team.creator.save()
    team.tester.save()
    return team, [task.pk for task in tasks]


@pytest.mark.parametrize(
    ("sort", "order"),
    [
        # Indexes into the sortable fixture rows: 0 "b", 1 untitled, 2 "a".
        ("-since", [0, 2, 1]),
        ("since", [1, 2, 0]),
        # Untitled tasks and tasks without a due date or assignee come last both ways.
        ("title", [2, 0, 1]),
        ("-title", [0, 2, 1]),
        ("due_date", [2, 0, 1]),
        ("-due_date", [0, 2, 1]),
        ("assignee", [2, 1, 0]),
        ("-assignee", [1, 2, 0]),
        # Priority by importance and status by workflow order, not alphabetically.
        ("priority", [0, 2, 1]),
        ("-priority", [1, 2, 0]),
        ("status", [1, 2, 0]),
        ("-status", [0, 2, 1]),
    ],
)
def test_sort_by_column(sortable, sort, order):
    team, pks = sortable

    tasks = sort_tasks(project_tasks(team.dev, team.project), sort)

    assert [task.pk for task in tasks] == [pks[i] for i in order]


def test_assignees_without_a_name_sort_by_member_number(team, task_in):
    # Shown as "Member 4" and "Member 5"; account codes in the opposite order must not matter.
    team.dev.account_code, team.dev2.account_code = "ZZZZZZZZZZ", "AAAAAAAAAA"
    team.dev.save()
    team.dev2.save()
    second = task_in(Status.TODO, team.dev2, team.dev2)
    first = task_in(Status.TODO, team.dev, team.dev)

    tasks = sort_tasks(project_tasks(team.dev, team.project), "assignee")

    assert team.dev_membership.number < team.dev2_membership.number
    assert [task.pk for task in tasks] == [first.pk, second.pk]


def test_ties_are_broken_by_id(team, task_in):
    first, second = task_in(Status.DRAFT, team.creator), task_in(Status.DRAFT, team.creator)

    tasks = sort_tasks(project_tasks(team.dev, team.project), "status")

    assert [task.pk for task in tasks] == [first.pk, second.pk]


# --- release marker in pool lists ---


def test_listed_marker_matches_the_task_page(team, task_in):
    released = task_in(Status.TODO, team.dev, team.dev)
    project_services.remove_member(actor=team.owner, membership=team.dev_membership)
    task_in(Status.TODO)  # a pooled task that was never released

    tasks = with_release_marker(
        filter_tasks(project_tasks(team.manager, team.project), team.manager, "development_pool")
    )

    markers = {task.pk: release_marker(task) for task in tasks}
    assert markers[released.pk] == release_marker(Task.objects.get(pk=released.pk))
    assert markers[released.pk]["user"] == team.dev
    assert list(markers.values()).count(None) == 1


def test_listed_markers_take_one_query(team, task_in, django_assert_num_queries):
    for _ in range(3):
        task_in(Status.TODO, team.dev, team.dev)
    project_services.remove_member(actor=team.owner, membership=team.dev_membership)
    tasks = with_release_marker(project_tasks(team.manager, team.project))

    # One query for the tasks and one for their latest assignment events.
    with django_assert_num_queries(2):
        [release_marker(task) for task in tasks]


# --- the list page ---


def test_page_defaults_to_my_tasks_sorted_by_since(client, board):
    client.force_login(board.creator)

    response = client.get(reverse("task_list", args=[board.project.pk]))

    assert (response.context["filter"], response.context["sort"]) == ("my", "-since")
    assert names(response.context["page"]) == ["draft_mine"]


def test_page_falls_back_on_unknown_parameters(client, board):
    client.force_login(board.creator)

    response = client.get(
        reverse("task_list", args=[board.project.pk]), {"filter": "bogus", "sort": "-pk"}
    )

    assert (response.context["filter"], response.context["sort"]) == ("my", "-since")


def test_page_applies_filter_and_sort(client, board):
    client.force_login(board.dev)

    response = client.get(
        reverse("task_list", args=[board.project.pk]),
        {"filter": "development_pool", "sort": "title"},
    )

    assert names(response.context["page"]) == ["rework_pool", "todo_pool"]


def test_header_link_reverses_the_current_sort(client, board):
    client.force_login(board.dev)

    response = client.get(reverse("task_list", args=[board.project.pk]), {"sort": "title"})

    content = response.content.decode()
    assert "sort=-title" in content
    assert "sort=priority" in content


def test_pool_tab_shows_release_marker(client, team, task_in):
    task_in(Status.TODO, team.dev, team.dev)
    project_services.remove_member(actor=team.owner, membership=team.dev_membership)
    client.force_login(team.manager)
    url = reverse("task_list", args=[team.project.pk])

    pool = client.get(url, {"filter": "development_pool"}).content.decode()
    everything = client.get(url, {"filter": "all"}).content.decode()

    assert "member removed" in pool
    assert "member removed" not in everything


def test_pagination_keeps_filter_and_sort(client, team, task_in):
    for _ in range(51):
        task_in(Status.TODO)
    client.force_login(team.dev)

    response = client.get(
        reverse("task_list", args=[team.project.pk]),
        {"filter": "development_pool", "sort": "status"},
    )

    # The link is HTML-escaped (&amp;), as attribute values should be; browsers read it as &.
    assert "?filter=development_pool&sort=status&page=2" in html.unescape(response.content.decode())


def test_pagination_of_default_list_names_its_filter_and_sort(client, team, task_in):
    """Without them in the link, task-filter.js would open the filter saved in another tab."""
    for _ in range(51):
        task_in(Status.IN_PROGRESS, team.dev, team.dev, team.tester)
    client.force_login(team.dev)

    response = client.get(reverse("task_list", args=[team.project.pk]))

    expected = f"?filter={DEFAULT_FILTER}&sort={DEFAULT_SORT}&page=2"
    assert expected in html.unescape(response.content.decode())
