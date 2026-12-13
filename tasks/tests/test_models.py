import pytest
from django.db import IntegrityError

from tasks.models import Task

pytestmark = pytest.mark.django_db

# Participants by letter: a = draft owner, d = developer, t = tester, None = empty.
VALID = [
    ("draft", "a", None, None),
    ("draft", None, None, None),
    ("todo", "d", "d", None),
    ("todo", None, None, "t"),
    ("in_progress", "d", "d", "t"),
    ("ready_for_testing", "t", "d", "t"),
    ("ready_for_testing", None, "d", None),
    ("testing", "t", "d", "t"),
    ("rework", "d", "d", "t"),
    ("rework", None, None, "t"),
    ("production", None, "d", "t"),
    ("closed", None, "d", "t"),
]

INVALID = [
    ("draft", "a", "d", None),
    ("draft", "a", None, "t"),
    ("todo", "d", None, None),
    ("todo", "a", "d", None),
    ("todo", None, "d", None),
    ("in_progress", None, None, None),
    ("in_progress", None, "d", None),
    ("ready_for_testing", "t", "d", None),
    ("ready_for_testing", None, "d", "t"),
    ("testing", None, "d", "t"),
    ("rework", None, "d", "t"),
    ("production", "d", "d", "t"),
    ("closed", "a", None, None),
]


@pytest.fixture
def make_task(make_project, make_user):
    project = make_project()
    users = {"a": project.owner, "d": make_user("dev"), "t": make_user("tester"), None: None}

    def make(status, assignee, developer, tester):
        return Task.objects.create(
            project=project,
            created_by=project.owner,
            status=status,
            assignee=users[assignee],
            developer=users[developer],
            tester=users[tester],
        )

    return make


@pytest.mark.parametrize("participants", VALID, ids=lambda p: "-".join(map(str, p)))
def test_participants_matching_status_are_accepted(make_task, participants):
    make_task(*participants)


@pytest.mark.parametrize("participants", INVALID, ids=lambda p: "-".join(map(str, p)))
def test_participants_not_matching_status_are_rejected(make_task, participants):
    with pytest.raises(IntegrityError):
        make_task(*participants)


def test_display_name_falls_back_to_id(make_task):
    task = make_task("draft", "a", None, None)

    assert task.display_name == f"Task #{task.pk}"
    task.title = "Fix login"
    assert task.display_name == "Fix login"
