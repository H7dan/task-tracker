import re
from pathlib import Path

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from projects.access import (
    ensure_project_writable,
    get_active_membership,
    get_permissions,
    require_permission,
)
from projects.models import MembershipRole
from projects.permissions import ROLE_PERMISSIONS

Role = MembershipRole.Role

pytestmark = pytest.mark.django_db


def test_every_role_has_a_mapping():
    assert set(ROLE_PERMISSIONS) == set(Role.values)


def doc_section(path, heading):
    doc = Path(__file__).resolve().parents[2] / "docs/low-level" / path
    return doc.read_text(encoding="utf-8").split(f"## {heading}")[1].split("\n## ")[0]


def documented_role_permissions():
    """Role -> codes: the Phase 1 "Role mapping" table plus the "Roles" column of later phases."""
    mapping = {}
    section = doc_section("phase-1/permissions.md", "Role mapping")
    for role, codes in re.findall(r"^\| `(\w+)` \| (.+) \|$", section, re.MULTILINE):
        mapping[role] = set(re.findall(r"`([\w.]+)`", codes))
    section = doc_section("phase-2/permissions.md", "Permission codes")
    for code, roles in re.findall(r"^\| `([\w.]+)` \| .+ \| (.+) \|$", section, re.MULTILINE):
        for role in re.findall(r"`(\w+)`", roles):
            mapping[role].add(code)
    return mapping


def test_role_permissions_match_the_documentation():
    # Roles are rules from the documents; this catches the code and the table drifting apart.
    assert ROLE_PERMISSIONS == documented_role_permissions()


def test_project_admin_has_no_task_permissions():
    assert not any(code.startswith("task.") for code in ROLE_PERMISSIONS[Role.PROJECT_ADMIN])


def test_observer_has_no_permissions():
    assert ROLE_PERMISSIONS[Role.OBSERVER] == set()


def test_permissions_of_several_roles_are_combined(make_project, make_user, add_member):
    membership = add_member(make_project(), make_user("bob"), Role.DEVELOPER, Role.TESTER)

    assert get_permissions(membership) == (
        ROLE_PERMISSIONS[Role.DEVELOPER] | ROLE_PERMISSIONS[Role.TESTER]
    )


def test_member_without_roles_has_no_permissions(make_project, make_user, add_member):
    assert get_permissions(add_member(make_project(), make_user("bob"))) == set()


def test_removed_or_missing_member_has_no_active_membership(make_project, make_user, add_member):
    project = make_project()
    removed = add_member(project, make_user("bob"))
    removed.status, removed.removed_at = "removed", timezone.now()
    removed.save()

    assert get_active_membership(removed.user, project) is None
    assert get_active_membership(make_user("stranger"), project) is None
    assert get_active_membership(project.owner, project) is not None


def test_require_permission_returns_membership_with_the_code(make_project):
    project = make_project()

    membership = require_permission(project.owner, project, "project.manage_roles")

    assert membership.user == project.owner


def test_require_permission_rejects_member_without_the_code(make_project, make_user, add_member):
    project = make_project()
    bob = make_user("bob")
    add_member(project, bob, Role.DEVELOPER)

    with pytest.raises(PermissionDenied):
        require_permission(bob, project, "project.manage_roles")


def test_require_permission_rejects_non_member(make_project, make_user):
    with pytest.raises(PermissionDenied):
        require_permission(make_user("stranger"), make_project(), "project.edit_settings")


def test_closed_project_is_not_writable(make_project):
    project = make_project()
    ensure_project_writable(project)

    project.closed_at = timezone.now()
    with pytest.raises(ValidationError):
        ensure_project_writable(project)
