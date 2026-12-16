"""Member names inside a project: "Member N", duplicate names, and the profile card."""

import pytest
from django.urls import reverse

from projects import services
from projects.models import MembershipRole
from projects.selectors import member_directory
from tasks.models import Task

Role = MembershipRole.Role

pytestmark = pytest.mark.django_db


def labels(project):
    return {m.user.username: m.label for m in member_directory(project).values()}


def card_url(project, number):
    return reverse("member_card", args=[project.pk, number])


def page(client, url_name, *args):
    return client.get(reverse(url_name, args=args)).content.decode()


# --- member_directory ---


def test_member_without_name_is_shown_by_number(make_project, make_user, add_member):
    project = make_project(owner=make_user("owner", first_name="Olga"))
    add_member(project, make_user("bob"))

    assert labels(project) == {"owner": "Olga", "bob": "Member 2"}


def test_same_names_get_the_number(make_project, make_user, add_member):
    project = make_project(owner=make_user("owner", first_name="Bob"))
    add_member(project, make_user("bob", first_name="Bob"))
    add_member(project, make_user("carol", first_name="Carol"))

    assert labels(project) == {"owner": "Bob (#1)", "bob": "Bob (#2)", "carol": "Carol"}


def test_former_members_stay_in_the_directory(make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob"))
    services.remove_member(actor=project.owner, membership=membership)

    assert labels(project)["bob"] == "Member 2"


# --- names on project pages ---


def test_project_pages_link_names_to_cards_and_hide_account_codes(
    client, make_project, make_user, add_member
):
    project = make_project()
    bob = make_user("bob")
    membership = add_member(project, bob, Role.DEVELOPER)
    # A service call, so the audit log has an event about Bob.
    services.assign_role(actor=project.owner, membership=membership, role=Role.TESTER)
    task = Task.objects.create(
        project=project,
        created_by=project.owner,
        status=Task.Status.TODO,
        assignee=bob,
        developer=bob,
    )
    client.force_login(project.owner)

    urls = [
        reverse("task_list", args=[project.pk]) + "?filter=all",
        reverse("task_detail", args=[project.pk, task.pk]),
        reverse("project_members", args=[project.pk]),
        reverse("audit_log", args=[project.pk]),
    ]

    link = f'href="{card_url(project, 2)}"'
    for url in urls:
        content = client.get(url).content.decode()
        assert link in content, url
        assert "Member 2" in content, url
        assert bob.account_code not in content, url
        assert project.owner.account_code not in content, url


def test_participant_choices_use_member_names(client, make_project, make_user, add_member):
    project = make_project()
    add_member(project, make_user("bob"), Role.DEVELOPER)
    task = Task.objects.create(project=project, created_by=project.owner, status=Task.Status.TODO)
    client.force_login(project.owner)

    content = page(client, "task_assign", project.pk, task.pk)

    assert ">Member 2</option>" in content


def test_only_own_profile_shows_the_account_code(client, make_user):
    alice = make_user("alice")
    client.force_login(alice)

    assert alice.account_code in page(client, "profile")


def test_pending_invitations_show_the_inviter_name_when_there_is_one(
    client, make_project, make_user
):
    named = make_project(owner=make_user("olga", first_name="Olga"), name="Apollo")
    unnamed = make_project(owner=make_user("owner"), name="Gemini")
    bob = make_user("bob")
    for project in (named, unnamed):
        services.invite_member(actor=project.owner, project=project, account_code=bob.account_code)
    client.force_login(bob)

    content = page(client, "invitation_list")

    assert "Apollo" in content and "Gemini" in content
    assert "Olga" in content
    assert "Unnamed user" not in content
    assert unnamed.owner.account_code not in content


def test_pending_invitations_of_a_project_show_invited_user(client, make_project, make_user):
    project = make_project()
    bob = make_user("bob")
    services.invite_member(actor=project.owner, project=project, account_code=bob.account_code)
    client.force_login(project.owner)

    content = page(client, "project_members", project.pk)

    assert "Invited user" in content
    assert bob.account_code not in content


# --- profile card ---


def test_card_shows_name_roles_joining_date_and_open_tasks(
    client, make_project, make_user, add_member
):
    project = make_project()
    bob = make_user("bob", first_name="Bob")
    membership = add_member(project, bob, Role.DEVELOPER, Role.TESTER)
    for status in (Task.Status.IN_PROGRESS, Task.Status.CLOSED):
        # In progress Bob is the assignee; a closed task has no assignee but keeps its developer.
        assignee = bob if status == Task.Status.IN_PROGRESS else None
        Task.objects.create(
            project=project,
            created_by=project.owner,
            status=status,
            assignee=assignee,
            developer=bob,
        )
    client.force_login(project.owner)

    content = client.get(card_url(project, 2)).content.decode()

    assert "Bob" in content
    assert "Developer" in content and "Tester" in content
    assert membership.activated_at.strftime("%Y-%m-%d") in content
    assert "Open tasks: 1" in content


def test_card_of_former_member_shows_only_the_name(client, make_project, make_user, add_member):
    project = make_project()
    membership = add_member(project, make_user("bob", first_name="Bob"), Role.DEVELOPER)
    services.remove_member(actor=project.owner, membership=membership)
    client.force_login(project.owner)

    content = client.get(card_url(project, 2)).content.decode()

    assert "Bob" in content
    assert "No longer a member" in content
    assert "Developer" not in content


def test_card_is_hidden_from_non_members_and_unknown_numbers(client, make_project, make_user):
    project = make_project()
    client.force_login(make_user("stranger"))
    assert client.get(card_url(project, 1)).status_code == 404

    client.force_login(project.owner)
    assert client.get(card_url(project, 99)).status_code == 404
