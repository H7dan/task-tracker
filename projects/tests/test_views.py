import pytest
from django.urls import reverse

from config.errors import NOT_FOUND, PERMISSION_DENIED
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
def test_non_member_gets_404(client, make_project, make_user, name, method, post_error):
    project = make_project()
    client.force_login(make_user("stranger"))

    response = getattr(client, method)(reverse(name, args=[project.pk]))

    if method == "post":
        assert post_error(response) == (reverse("project_list"), [NOT_FOUND])
    else:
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
    assert "Member 2" in page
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


def test_member_roles_post_requires_manage_roles(
    client, make_project, make_user, add_member, post_error
):
    project = make_project()
    manager = add_member(project, make_user("bob"), Role.MANAGER)
    client.force_login(manager.user)

    response = client.post(
        reverse("project_member_roles", args=[project.pk, manager.pk]), {"roles": []}
    )

    assert post_error(response) == (reverse("project_list"), [PERMISSION_DENIED])
    assert roles_of(manager) == {Role.MANAGER}


def test_member_roles_post_of_other_project_member_is_not_found(
    client, make_project, make_user, post_error
):
    project = make_project()
    other = make_project(owner=make_user("carol"))
    client.force_login(project.owner)

    response = client.post(
        reverse("project_member_roles", args=[project.pk, other.memberships.get().pk]),
        {"roles": []},
    )

    assert post_error(response) == (reverse("project_list"), [NOT_FOUND])


# --- invitations ---


def invite(project, user):
    from projects.services import invite_member

    return invite_member(actor=project.owner, project=project, account_code=user.account_code)


def test_members_page_shows_invite_form_only_with_manage_members(
    client, make_project, make_user, add_member
):
    project = make_project()
    manager = make_user("bob")
    add_member(project, manager, Role.MANAGER)
    url = reverse("project_members", args=[project.pk])

    client.force_login(project.owner)
    assert 'name="account_code"' in client.get(url).content.decode()
    client.force_login(manager)
    assert 'name="account_code"' not in client.get(url).content.decode()


def test_invite_post_creates_invitation(client, make_project, make_user):
    project, bob = make_project(), make_user("bob")
    client.force_login(project.owner)

    response = client.post(
        reverse("project_invite", args=[project.pk]), {"account_code": bob.account_code}
    )

    assert response.url == reverse("project_members", args=[project.pk])
    assert project.invitations.get().user == bob


def test_invite_post_shows_service_error(client, make_project):
    project = make_project()
    client.force_login(project.owner)

    response = client.post(
        reverse("project_invite", args=[project.pk]),
        {"account_code": "AAAAA-AAAAA"},
        follow=True,
    )

    assert "No account has this code." in response.content.decode()


def test_invite_post_requires_manage_members(
    client, make_project, make_user, add_member, post_error
):
    project = make_project()
    manager = make_user("bob")
    add_member(project, manager, Role.MANAGER)
    client.force_login(manager)

    response = client.post(
        reverse("project_invite", args=[project.pk]),
        {"account_code": make_user("carol").account_code},
    )

    assert post_error(response) == (reverse("project_list"), [PERMISSION_DENIED])
    assert not project.invitations.exists()


def test_revoke_post_revokes_invitation(client, make_project, make_user):
    project = make_project()
    invitation = invite(project, make_user("bob"))
    client.force_login(project.owner)

    client.post(reverse("project_invitation_revoke", args=[project.pk, invitation.pk]))

    invitation.refresh_from_db()
    assert invitation.revoked_at is not None


def test_revoke_post_of_other_project_invitation_is_not_found(
    client, make_project, make_user, post_error
):
    project = make_project()
    other = make_project(owner=make_user("carol"))
    invitation = invite(other, make_user("bob"))
    client.force_login(project.owner)

    response = client.post(reverse("project_invitation_revoke", args=[project.pk, invitation.pk]))

    assert post_error(response) == (reverse("project_list"), [NOT_FOUND])


@pytest.mark.parametrize("name", ["project_invite", "project_invitation_revoke"])
def test_invitation_posts_of_non_member_are_not_found(
    client, make_project, make_user, name, post_error
):
    project = make_project()
    invitation = invite(project, make_user("bob"))
    client.force_login(make_user("stranger"))
    args = [project.pk] if name == "project_invite" else [project.pk, invitation.pk]

    assert post_error(client.post(reverse(name, args=args))) == (
        reverse("project_list"),
        [NOT_FOUND],
    )


def test_project_list_links_pending_invitations_with_count(client, make_project, make_user):
    bob = make_user("bob")
    invite(make_project(), bob)
    client.force_login(bob)

    content = client.get(reverse("project_list")).content.decode()

    assert reverse("invitation_list") in content
    assert "(1)" in content


def test_other_users_never_see_logins(client, make_project, make_user, add_member):
    owner = make_user("ownerlogin")
    project = make_project(owner=owner)
    add_member(project, make_user("memberlogin"))
    invite(project, make_user("inviteelogin"))
    client.force_login(owner)

    members_page = client.get(reverse("project_members", args=[project.pk])).content.decode()
    client.force_login(project.invitations.get().user)
    invitations_page = client.get(reverse("invitation_list")).content.decode()

    for login in ["ownerlogin", "memberlogin", "inviteelogin"]:
        assert login not in members_page
        assert login not in invitations_page
    assert "Member 2" in members_page


@pytest.mark.parametrize(
    ("url_name", "current"),
    [
        ("task_list", "Tasks"),
        ("project_members", "Members"),
        ("audit_log", "Audit log"),
        ("project_settings", "Settings"),
    ],
)
def test_project_pages_mark_their_section_tab(client, make_project, url_name, current):
    project = make_project()
    client.force_login(project.owner)

    content = client.get(reverse(url_name, args=[project.pk])).content.decode()

    assert f'<span aria-current="page">{current}</span>' in content


def test_settings_tab_only_with_edit_settings(client, make_project, make_user, add_member):
    project = make_project()
    settings_url = reverse("project_settings", args=[project.pk])
    client.force_login(add_member(project, make_user("bob"), "developer").user)

    assert settings_url not in client.get(reverse("task_list", args=[project.pk])).content.decode()
    client.force_login(project.owner)
    assert settings_url in client.get(reverse("task_list", args=[project.pk])).content.decode()


def test_create_project_page_links_back_to_projects(client, make_user):
    client.force_login(make_user())

    content = client.get(reverse("project_create")).content.decode()

    assert f'<a href="{reverse("project_list")}">← Projects</a>' in content
