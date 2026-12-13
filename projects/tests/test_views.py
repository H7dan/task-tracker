import pytest
from django.urls import reverse

from projects.models import MembershipRole, Project

Role = MembershipRole.Role

pytestmark = pytest.mark.django_db


def roles_of(membership):
    return set(membership.roles.values_list("role", flat=True))


def test_home_redirects_to_project_list(client, make_user):
    client.force_login(make_user())
    assert client.get("/").url == reverse("project_list")


def test_project_list_requires_sign_in(client):
    assert client.get(reverse("project_list")).url.startswith(reverse("login"))


def test_project_list_shows_only_active_memberships(client, make_project, make_user):
    alice = make_user("alice")
    make_project(owner=alice, name="Mine")
    make_project(name="Foreign")
    client.force_login(alice)

    content = client.get(reverse("project_list")).content.decode()

    assert "Mine" in content
    assert "Foreign" not in content


def test_create_project_redirects_to_project(client, make_user):
    client.force_login(make_user())

    response = client.post(reverse("project_create"), {"name": "Apollo", "description": ""})

    project = Project.objects.get()
    assert response.url == reverse("project_detail", args=[project.pk])


@pytest.mark.parametrize(
    ("name", "method"),
    [
        ("project_detail", "get"),
        ("project_members", "get"),
        ("project_settings", "get"),
        ("project_settings", "post"),
    ],
)
def test_non_member_gets_404(client, make_project, make_user, name, method):
    project = make_project()
    client.force_login(make_user("stranger"))

    response = getattr(client, method)(reverse(name, args=[project.pk]))

    assert response.status_code == 404


def test_settings_require_edit_settings(client, make_project, make_user, add_member):
    project = make_project()
    manager = make_user("bob")
    add_member(project, manager, Role.MANAGER)
    client.force_login(manager)

    assert client.get(reverse("project_settings", args=[project.pk])).status_code == 403


def test_settings_save_name(client, make_project):
    project = make_project(name="Apollo")
    client.force_login(project.owner)

    client.post(
        reverse("project_settings", args=[project.pk]), {"name": "Artemis", "description": ""}
    )

    project.refresh_from_db()
    assert project.name == "Artemis"


def test_members_page_shows_role_checkboxes_only_with_manage_roles(
    client, make_project, make_user, add_member
):
    project = make_project()
    developer = make_user("bob")
    add_member(project, developer, Role.DEVELOPER)

    client.force_login(project.owner)
    assert (
        'name="roles"' in client.get(reverse("project_members", args=[project.pk])).content.decode()
    )
    client.force_login(developer)
    page = client.get(reverse("project_members", args=[project.pk])).content.decode()
    assert "bob" in page
    assert 'name="roles"' not in page


def test_member_roles_post_assigns_and_revokes(client, make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"), Role.OBSERVER)
    client.force_login(project.owner)

    client.post(
        reverse("project_member_roles", args=[project.pk, membership.pk]),
        {"roles": [Role.DEVELOPER, Role.TESTER]},
    )

    assert roles_of(membership) == {Role.DEVELOPER, Role.TESTER}


def test_member_roles_post_changes_nothing_when_one_change_fails(client, make_project):
    project = make_project()
    owner_membership = project.memberships.get()
    client.force_login(project.owner)

    # Adds developer but drops project_admin, which the owner must keep.
    response = client.post(
        reverse("project_member_roles", args=[project.pk, owner_membership.pk]),
        {"roles": [Role.MANAGER, Role.TASK_CREATOR, Role.DEVELOPER]},
        follow=True,
    )

    assert "keeps the project administrator role" in response.content.decode()
    assert roles_of(owner_membership) == {Role.PROJECT_ADMIN, Role.MANAGER, Role.TASK_CREATOR}


def test_member_roles_post_requires_manage_roles(client, make_project, make_user, add_member):
    project = make_project()
    manager = add_member(project, make_user("bob"), Role.MANAGER)
    client.force_login(manager.user)

    response = client.post(
        reverse("project_member_roles", args=[project.pk, manager.pk]), {"roles": []}
    )

    assert response.status_code == 403
    assert roles_of(manager) == {Role.MANAGER}


def test_member_roles_post_of_other_project_member_gets_404(client, make_project, make_user):
    project = make_project()
    other = make_project(owner=make_user("carol"))
    client.force_login(project.owner)

    response = client.post(
        reverse("project_member_roles", args=[project.pk, other.memberships.get().pk]),
        {"roles": []},
    )

    assert response.status_code == 404
