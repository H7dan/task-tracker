import datetime

import pytest
from django.urls import reverse

from config.errors import NOT_FOUND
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
        ("task_assign", "get", True),
        ("task_tester", "get", True),
    ],
)
def test_non_member_gets_404(client, task, make_user, name, method, with_task, post_error):
    client.force_login(make_user("stranger"))
    args = [task.project_id, task.pk] if with_task else [task.project_id]

    response = getattr(client, method)(reverse(name, args=args))

    if method == "post":
        assert post_error(response) == (reverse("project_list"), [NOT_FOUND])
    else:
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


def test_non_member_gets_404_on_transition(client, task, make_user):
    client.force_login(make_user("stranger"))

    response = client.get(transition_url(task, "todo"))

    assert response.status_code == 404


# --- step 1.6: transitions, assignment, history ---


def transition_url(task, to_status):
    return reverse("task_transition", args=[task.project_id, task.pk, to_status])


def test_detail_shows_only_allowed_transitions(client, task, make_user, add_member):
    client.force_login(task.project.owner)
    content = client.get(task_url("task_detail", task)).content.decode()
    # The owner is the draft assignee with task_creator and manager.
    assert transition_url(task, "todo") in content
    assert transition_url(task, "closed") in content

    signed_in_member(client, task, make_user, add_member, Role.DEVELOPER)
    content = client.get(task_url("task_detail", task)).content.decode()
    assert transition_url(task, "todo") not in content


def test_transition_form_is_prefilled_with_default_comment(client, task):
    client.force_login(task.project.owner)

    response = client.get(transition_url(task, "todo"))

    assert response.context["form"].initial["comment"] == "Task is ready for work"


def test_transition_page_rejects_actor_without_permission(client, task, make_user, add_member):
    signed_in_member(client, task, make_user, add_member, Role.DEVELOPER)

    assert client.get(transition_url(task, "todo")).status_code == 403


def test_transition_outside_the_table_is_404(client, task):
    client.force_login(task.project.owner)

    assert client.get(transition_url(task, "production")).status_code == 404


def test_finalize_through_the_page_with_developer(client, task, make_user, add_member):
    dev = make_user("dev")
    add_member(task.project, dev, Role.DEVELOPER)
    client.force_login(task.project.owner)

    response = client.post(
        transition_url(task, "todo"), {"comment": "Ready", "developer": dev.pk, "tester": ""}
    )

    assert response.url == task_url("task_detail", task)
    task.refresh_from_db()
    assert (task.status, task.assignee) == (Task.Status.TODO, dev)
    response = client.get(task_url("task_detail", task))
    [item] = response.context["history"]
    assert (item["from"], item["to"], item["event"].changes["comment"]) == (
        "Draft",
        "To do",
        "Ready",
    )
    # The history belongs to the page body only, never to the <title>.
    assert response.content.decode().count("Status history") == 1


def test_status_history_is_a_closed_panel_with_its_size(client, task):
    client.force_login(task.project.owner)
    client.post(transition_url(task, "todo"), {"comment": "Ready to go", "developer": ""})

    content = client.get(task_url("task_detail", task)).content.decode()

    # No "open" attribute: the panel starts closed, but its rows are still in the page.
    assert '<details class="history collapsible">' in content
    assert "<summary>Status history (1)</summary>" in content
    assert "Ready to go" in content


def test_transition_page_requires_comment(client, task):
    client.force_login(task.project.owner)

    response = client.post(transition_url(task, "todo"), {"comment": "  "})

    assert response.status_code == 200
    task.refresh_from_db()
    assert task.status == Task.Status.DRAFT


def test_manager_sends_task_to_pool_through_assign_page(client, task, make_user, add_member):
    dev = make_user("dev")
    add_member(task.project, dev, Role.DEVELOPER)
    Task.objects.filter(pk=task.pk).update(status="todo", assignee=dev, developer=dev)
    client.force_login(task.project.owner)
    assert (
        task_url("task_assign", task) in client.get(task_url("task_detail", task)).content.decode()
    )

    response = client.post(task_url("task_assign", task), {"user": ""})

    assert response.url == task_url("task_detail", task)
    task.refresh_from_db()
    assert task.assignee is None
    assert "Development pool" in client.get(task_url("task_detail", task)).content.decode()


def test_assign_page_requires_task_assign(client, task, make_user, add_member):
    Task.objects.filter(pk=task.pk).update(status="todo", assignee=None)
    signed_in_member(client, task, make_user, add_member, Role.TASK_CREATOR, Role.DEVELOPER)

    assert client.get(task_url("task_assign", task)).status_code == 403
    assert client.get(task_url("task_tester", task)).status_code == 403


def test_list_shows_since_column(client, task):
    client.force_login(task.project.owner)

    content = client.get(reverse("task_list", args=[task.project_id])).content.decode()

    assert 'sort=since">Since</a>' in content


def test_detail_renders_action_dialogs_with_prefilled_comment(client, task):
    client.force_login(task.project.owner)

    response = client.get(task_url("task_detail", task))

    dialogs = {d["id"]: d for d in response.context["dialogs"]}
    assert set(dialogs) == {"dialog-todo", "dialog-closed"}
    assert dialogs["dialog-todo"]["primary"] and not dialogs["dialog-closed"]["primary"]
    content = response.content.decode()
    assert '<dialog id="dialog-todo"' in content
    assert "Task is ready for work" in content and "Task cancelled" in content


# --- step 1.10: unsent transition comments ---


def test_transition_forms_carry_one_draft_key_per_transition(client, task):
    """The dialog and the page share a key, so a draft survives either way of sending it."""
    client.force_login(task.project.owner)
    key = f'data-comment-key="transitionComment:{task.pk}:todo"'

    detail = client.get(task_url("task_detail", task)).content.decode()
    page = client.get(transition_url(task, "todo")).content.decode()

    assert key in detail and key in page
    # Each transition keeps its own draft.
    assert f'data-comment-key="transitionComment:{task.pk}:closed"' in detail


# --- step 3.2: interface consistency ---


def test_detail_shows_times_in_site_format(client, task):
    Task.objects.filter(pk=task.pk).update(
        created_at=datetime.datetime(2026, 12, 17, 9, 5, tzinfo=datetime.UTC),
        due_date=datetime.date(2026, 12, 20),
    )
    client.force_login(task.project.owner)

    content = client.get(task_url("task_detail", task)).content.decode()

    assert "2026-12-17 09:05" in content
    assert "2026-12-20" in content


@pytest.mark.parametrize("name", ["task_assign", "task_tester"])
def test_participant_page_links_back_to_task(client, task, name):
    Task.objects.filter(pk=task.pk).update(status="todo", assignee=None)
    client.force_login(task.project.owner)

    content = client.get(task_url(name, task)).content.decode()

    assert f'<a href="{task_url("task_detail", task)}">← {task.display_name}</a>' in content
    assert f"· {task.project.name}</title>" in content


def test_edit_page_saves_with_save_button_and_links_back(client, task):
    client.force_login(task.project.owner)

    content = client.get(task_url("task_edit", task)).content.decode()

    assert f'<a href="{task_url("task_detail", task)}">← {task.display_name}</a>' in content
    assert '<button type="submit" class="button primary">Save</button>' in content
