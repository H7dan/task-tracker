"""Permission checks and the project lock shared by project, task, and comment services."""

from django.core.exceptions import PermissionDenied, ValidationError

from .models import MembershipRole, Project, ProjectMembership
from .permissions import ROLE_PERMISSIONS


def lock_project(project):
    """Lock the project row and return it fresh; the first step of every write in a project.

    Writes to one project then run one at a time, so no write slips past closing or
    a member's removal (docs/architecture.md, Transactions and locking). Rows read after
    it are current. Call it inside transaction.atomic, before any other lock.
    """
    return Project.objects.select_for_update().get(pk=project.pk)


def get_active_membership(user, project):
    """Return the user's active membership in the project, or None."""
    return ProjectMembership.objects.filter(
        project=project, user=user, status=ProjectMembership.Status.ACTIVE
    ).first()


def get_permissions(membership):
    """Combine the permission codes of all the membership's roles."""
    codes = set()
    for role in membership.roles.values_list("role", flat=True):
        codes |= ROLE_PERMISSIONS[role]
    return codes


def member_permissions(user, project):
    """Permission codes of the user's active membership; empty for non-members."""
    membership = get_active_membership(user, project)
    return get_permissions(membership) if membership else set()


def require_permission(user, project, code):
    """Return the active membership, or raise PermissionDenied if it lacks the code."""
    membership = get_active_membership(user, project)
    if membership is None or code not in get_permissions(membership):
        raise PermissionDenied
    return membership


def has_role(user, project, role):
    """Whether the user is an active member holding the role; validates assigned users."""
    return MembershipRole.objects.filter(
        membership__project=project,
        membership__user=user,
        membership__status=ProjectMembership.Status.ACTIVE,
        role=role,
    ).exists()


def ensure_project_writable(project):
    """Reject writes to a closed project; only the owner's reopening is allowed there."""
    if project.is_closed:
        raise ValidationError("This project is closed and read-only.")
