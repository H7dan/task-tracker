"""Fixtures shared by the task tests."""

from types import SimpleNamespace

import pytest

from projects.models import MembershipRole
from tasks.models import Task

Role = MembershipRole.Role


@pytest.fixture
def team(make_project, make_user, add_member):
    """A project with one member per role; the owner holds the creator roles."""
    project = make_project()
    people = {"owner": project.owner, "project": project}
    for name, roles in {
        "creator": [Role.TASK_CREATOR],
        "manager": [Role.MANAGER],
        "dev": [Role.DEVELOPER],
        "dev2": [Role.DEVELOPER],
        "tester": [Role.TESTER],
        "tester2": [Role.TESTER],
        "admin": [Role.PROJECT_ADMIN],
        "observer": [Role.OBSERVER],
    }.items():
        people[name] = make_user(name)
        people[f"{name}_membership"] = add_member(project, people[name], *roles)
    return SimpleNamespace(**people)


@pytest.fixture
def task_in(team):
    """Factory: a task in a status with the given participants, written directly."""

    def make(status, assignee=None, developer=None, tester=None):
        return Task.objects.create(
            project=team.project,
            created_by=team.creator,
            status=status,
            assignee=assignee,
            developer=developer,
            tester=tester,
        )

    return make
