import pytest
from django.urls import reverse

from projects.models import MembershipRole
from tasks import services
from tasks.models import Task

Role = MembershipRole.Role

pytestmark = pytest.mark.django_db


@pytest.fixture
def task(make_project):
    project = make_project()
    return services.create_task(actor=project.owner, project=project)


def task_url(name, task):
    return reverse(name, args=[task.project_id, task.pk])


def signed_in_member(client, task, make_user, add_member, *roles):
    user = make_user("bob")
    add_member(task.project, user, *roles)
    client.force_login(user)
    return user


def test_project_page_redirects_to_task_list(client, task):
    client.force_login(task.project.owner)

    response = client.get(reverse("project_detail", args=[task.project_id]))

    assert response.url == reverse("task_list", args=[task.project_id])


@pytest.mark.parametrize(
    ("name", "method", "with_task"),
    [
        ("task_list", "get", False),
        ("task_create", "post", False),
        ("task_detail", "get", True),
        ("task_edit", "get", True),
        ("task_edit", "post", True),
        ("task_claim", "post", True),
    ],
)
def test_non_member_gets_404(client, task, make_user, name, method, with_task):
    client.force_login(make_user("stranger"))
    args = [task.project_id, task.pk] if with_task else [task.project_id]

    response = getattr(client, method)(reverse(name, args=args))

    assert response.status_code == 404


def test_task_of_another_project_gets_404(client, task, make_project):
    other = make_project(owner=task.project.owner, name="Other")
    client.force_login(task.project.owner)

    response = client.get(reverse("task_detail", args=[other.pk, task.pk]))

    assert response.status_code == 404


def test_create_redirects_to_edit_page(client, make_project):
    project = make_project()
    client.force_login(project.owner)

    response = client.post(reverse("task_create", args=[project.pk]))

    task = Task.objects.get()
    assert response.url == task_url("task_edit", task)


def test_create_button_only_with_task_create(client, task, make_user, add_member):
    list_url = reverse("task_list", args=[task.project_id])
    create_url = reverse("task_create", args=[task.project_id])
    client.force_login(task.project.owner)
    assert create_url in client.get(list_url).content.decode()

    signed_in_member(client, task, make_user, add_member, Role.DEVELOPER)
    assert create_url not in client.get(list_url).content.decode()


def test_list_shows_tasks_by_display_name(client, task):
    client.force_login(task.project.owner)

    content = client.get(reverse("task_list", args=[task.project_id])).content.decode()

    assert task.display_name in content


def test_list_is_paginated_by_50(client, task):
    for _ in range(50):
        services.create_task(actor=task.project.owner, project=task.project)
    client.force_login(task.project.owner)

    response = client.get(reverse("task_list", args=[task.project_id]), {"page": 2})

    assert len(response.context["page"].object_list) == 1


def test_detail_hides_edit_link_without_edit_permission(client, task, make_user, add_member):
    signed_in_member(client, task, make_user, add_member, Role.DEVELOPER)

    content = client.get(task_url("task_detail", task)).content.decode()

    assert task_url("task_edit", task) not in content


def test_edit_page_requires_edit_permission(client, task, make_user, add_member):
    signed_in_member(client, task, make_user, add_member, Role.DEVELOPER)

    assert client.get(task_url("task_edit", task)).status_code == 403


def test_edit_saves_fields(client, task):
    client.force_login(task.project.owner)

    response = client.post(
        task_url("task_edit", task),
        {"title": "Fix login", "description": "", "priority": "high", "due_date": "2027-01-31"},
    )

    assert response.url == task_url("task_detail", task)
    task.refresh_from_db()
    assert (task.title, task.priority, str(task.due_date)) == ("Fix login", "high", "2027-01-31")


def test_claim_button_and_claim_for_pooled_draft(client, task, make_user, add_member):
    Task.objects.filter(pk=task.pk).update(assignee=None)
    bob = signed_in_member(client, task, make_user, add_member, Role.TASK_CREATOR)
    claim_url = task_url("task_claim", task)
    assert claim_url in client.get(task_url("task_detail", task)).content.decode()

    response = client.post(claim_url)

    assert response.url == task_url("task_detail", task)
    task.refresh_from_db()
    assert task.assignee == bob


def test_claim_of_assigned_task_shows_error(client, task, make_user, add_member):
    signed_in_member(client, task, make_user, add_member, Role.TASK_CREATOR)

    response = client.post(task_url("task_claim", task), follow=True)

    assert "not in a pool" in response.content.decode()
