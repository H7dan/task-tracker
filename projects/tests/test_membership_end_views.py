"""Pages for removal, leaving, closing, reopening, and ownership transfer (step 1.7)."""

import pytest
from django.urls import reverse

from config.errors import PERMISSION_DENIED
from projects.models import MembershipRole
from tasks.models import Task

Role = MembershipRole.Role
Status = Task.Status

pytestmark = pytest.mark.django_db


@pytest.fixture
def project(make_project):
    return make_project()


@pytest.fixture
def dev(project, make_user, add_member):
    """A developer with an In progress task."""
    membership = add_member(project, make_user("dev", first_name="Dana"), Role.DEVELOPER)
    membership.task = Task.objects.create(
        project=project,
        created_by=project.owner,
        title="Fix login",
        status=Status.IN_PROGRESS,
        assignee=membership.user,
        developer=membership.user,
    )
    return membership


def url(name, project, *args):
    return reverse(name, args=[project.pk, *args])


# --- members page ---


def test_members_page_shows_remove_links_and_no_leave_for_owner(client, project, dev):
    client.force_login(project.owner)

    content = client.get(url("project_members", project)).content.decode()

    assert url("project_member_remove", project, dev.pk) in content
    owner_membership = project.memberships.get(user=project.owner)
    assert url("project_member_remove", project, owner_membership.pk) not in content
    # The dialog itself is the confirmation: no second question after it.
    assert "data-confirm" not in content.split('id="dialog-remove-')[1].split("</dialog>")[0]
    assert url("project_leave", project) not in content


def test_members_page_shows_leave_without_remove_links_to_member(client, project, dev):
    client.force_login(dev.user)

    content = client.get(url("project_members", project)).content.decode()

    assert url("project_leave", project) in content
    assert url("project_member_remove", project, dev.pk) not in content


# --- removal: a dialog on the members page, POST only ---


def test_remove_dialog_lists_open_tasks_with_release_result(client, project, dev):
    client.force_login(project.owner)

    content = client.get(url("project_members", project)).content.decode()

    assert f'id="dialog-remove-{dev.pk}"' in content
    assert "Fix login" in content
    assert "Moves to To do in the development pool" in content


def test_remove_requires_manage_members(client, project, dev, make_user, add_member, post_error):
    manager = add_member(project, make_user("manager"), Role.MANAGER).user
    client.force_login(manager)

    assert post_error(client.post(url("project_member_remove", project, dev.pk))) == (
        reverse("project_list"),
        [PERMISSION_DENIED],
    )
    assert client.get(url("project_member_remove", project, dev.pk)).status_code == 405


def test_remove_post_removes_and_redirects_to_members(client, project, dev):
    client.force_login(project.owner)

    response = client.post(url("project_member_remove", project, dev.pk))

    assert response.url == url("project_members", project)
    dev.refresh_from_db()
    assert dev.status == "removed"


def test_owner_cannot_be_removed_through_the_page(client, project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user
    client.force_login(admin)
    owner_membership = project.memberships.get(user=project.owner)

    response = client.post(url("project_member_remove", project, owner_membership.pk))

    assert response.url == url("project_members", project)
    owner_membership.refresh_from_db()
    assert owner_membership.status == "active"


# --- leaving ---


def test_leave_dialog_lists_own_tasks(client, project, dev):
    client.force_login(dev.user)

    content = client.get(url("project_members", project)).content.decode()

    assert 'id="dialog-leave"' in content
    assert "Fix login" in content
    assert "Moves to To do in the development pool" in content


def test_leave_post_redirects_to_project_list(client, project, dev):
    client.force_login(dev.user)

    response = client.post(url("project_leave", project))

    assert response.url == reverse("project_list")
    dev.refresh_from_db()
    assert dev.status == "removed"
    # The project is no longer reachable.
    assert client.get(url("project_members", project)).status_code == 404


def test_owner_cannot_leave_through_the_page(client, project):
    client.force_login(project.owner)

    response = client.post(url("project_leave", project))

    assert response.url == url("project_members", project)
    assert project.memberships.get(user=project.owner).status == "active"


# --- settings: closing, reopening, transfer ---


def test_settings_shows_owner_block_only_to_owner(client, project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user

    client.force_login(project.owner)
    assert (
        url("project_close", project)
        in client.get(url("project_settings", project)).content.decode()
    )

    client.force_login(admin)
    content = client.get(url("project_settings", project)).content.decode()
    assert url("project_close", project) not in content
    assert url("project_transfer", project) not in content


def test_owner_closes_and_reopens_through_settings(client, project):
    client.force_login(project.owner)

    assert client.post(url("project_close", project)).url == url("project_settings", project)
    project.refresh_from_db()
    assert project.is_closed
    content = client.get(url("project_settings", project)).content.decode()
    assert url("project_reopen", project) in content

    client.post(url("project_reopen", project))
    project.refresh_from_db()
    assert not project.is_closed


def test_non_owner_cannot_close(client, project, make_user, add_member, post_error):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user
    client.force_login(admin)

    assert post_error(client.post(url("project_close", project))) == (
        reverse("project_list"),
        [PERMISSION_DENIED],
    )
    project.refresh_from_db()
    assert not project.is_closed


def test_owner_transfers_ownership_through_settings(client, project, make_user, add_member):
    admin = add_member(project, make_user("admin"), Role.PROJECT_ADMIN).user
    client.force_login(project.owner)

    response = client.post(url("project_transfer", project), {"new_owner": admin.pk})

    assert response.url == url("project_settings", project)
    project.refresh_from_db()
    assert project.owner == admin


def test_transfer_form_offers_only_other_admins(client, project, make_user, add_member):
    add_member(project, make_user("manager", first_name="Manny"), Role.MANAGER)
    add_member(project, make_user("admin", first_name="Ada"), Role.PROJECT_ADMIN)
    client.force_login(project.owner)

    content = client.get(url("project_settings", project)).content.decode()

    assert "Ada" in content
    assert "Manny" not in content


# --- release marker on the task page ---


def test_task_page_shows_release_marker(client, project, dev):
    client.force_login(project.owner)
    client.post(url("project_member_remove", project, dev.pk))

    content = client.get(url("task_detail", project, dev.task.pk)).content.decode()

    assert "Released from <a" in content
    assert "Dana</a>: member removed" in content


# --- members page layout ---


def test_own_account_comes_first(client, project, make_user, add_member):
    # Aaron joined earlier and has the smaller number, but the viewer is always first.
    add_member(project, make_user("aaron", first_name="Aaron"))
    me = add_member(project, make_user("zed", first_name="Zed")).user
    client.force_login(me)

    content = client.get(url("project_members", project)).content.decode()

    assert content.index("Zed") < content.index("Aaron")
    assert "(you)" in content


def test_roles_open_in_a_dialog_read_only_without_manage_roles(client, project, dev):
    client.force_login(dev.user)

    content = client.get(url("project_members", project)).content.decode()

    assert f'id="dialog-roles-{dev.pk}"' in content
    assert "Developer" in content
    assert 'name="roles"' not in content


def test_invite_form_is_above_the_member_list(client, project):
    client.force_login(project.owner)

    content = client.get(url("project_members", project)).content.decode()

    assert content.index('name="account_code"') < content.index("<h2>Members</h2>")
