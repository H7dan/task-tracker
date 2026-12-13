"""Project services: creation, settings, and role changes.

Each service runs inside one transaction: lock, load permissions, check, change,
record the audit event. A failed check rolls everything back.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from audit.models import AuditEvent
from audit.services import record_event

from .access import ensure_project_writable, require_permission
from .models import MembershipRole, Project, ProjectMembership

Role = MembershipRole.Role
EventType = AuditEvent.EventType

CREATOR_ROLES = [Role.PROJECT_ADMIN, Role.MANAGER, Role.TASK_CREATOR]


@transaction.atomic
def create_project(actor, name, description=""):
    """Create a project owned by the actor, with an active membership holding CREATOR_ROLES.

    Raises ValidationError for an empty or too long name.
    """
    project = Project(name=name.strip(), description=description, created_by=actor, owner=actor)
    project.full_clean()
    project.save()
    membership = ProjectMembership.objects.create(
        project=project,
        user=actor,
        status=ProjectMembership.Status.ACTIVE,
        activated_at=timezone.now(),
    )
    MembershipRole.objects.bulk_create(
        MembershipRole(membership=membership, role=role) for role in CREATOR_ROLES
    )
    record_event(
        EventType.PROJECT_CREATED,
        project=project,
        actor=actor,
        target=project,
        changes={"name": project.name, "roles": list(CREATOR_ROLES)},
    )
    return project


@transaction.atomic
def update_project(actor, project, name, description):
    """Change the name and description; requires project.edit_settings.

    Records project.updated with old and new values of changed fields only, and
    nothing when no field changed. Raises ValidationError for a closed project or
    an invalid name.
    """
    require_permission(actor, project, "project.edit_settings")
    ensure_project_writable(project)

    new_values = {"name": name.strip(), "description": description}
    changes = {
        field: {"old": getattr(project, field), "new": value}
        for field, value in new_values.items()
        if getattr(project, field) != value
    }
    if not changes:
        return project
    for field, value in new_values.items():
        setattr(project, field, value)
    project.full_clean()
    project.save(update_fields=[*changes, "updated_at"])
    record_event(
        EventType.PROJECT_UPDATED, project=project, actor=actor, target=project, changes=changes
    )
    return project


def _lock_membership_for_role_change(actor, membership, role):
    """Shared start of assign_role and revoke_role: lock, permission, and state checks."""
    # Lock the row so concurrent role changes and removal of this member run one at a time.
    membership = (
        ProjectMembership.objects.select_for_update()
        .select_related("project", "user")
        .get(pk=membership.pk)
    )
    project = membership.project
    require_permission(actor, project, "project.manage_roles")
    ensure_project_writable(project)
    if membership.status != ProjectMembership.Status.ACTIVE:
        raise ValidationError("Roles can be changed only for active members.")
    if role not in Role.values:
        raise ValidationError(f"Unknown role: {role}.")
    return membership


@transaction.atomic
def assign_role(actor, membership, role):
    """Give an active member a role; requires project.manage_roles.

    Raises ValidationError when the member already holds the role, the membership
    is not active, or the project is closed.
    """
    membership = _lock_membership_for_role_change(actor, membership, role)
    if membership.roles.filter(role=role).exists():
        raise ValidationError(f"{membership.user} already has the {role} role.")
    membership.roles.create(role=role)
    record_event(
        EventType.ROLE_ASSIGNED,
        project=membership.project,
        actor=actor,
        target=membership,
        affected_user=membership.user,
        changes={"role": role},
    )


@transaction.atomic
def revoke_role(actor, membership, role):
    """Take a role from an active member; requires project.manage_roles.

    The owner keeps project_admin until ownership is transferred. Raises
    ValidationError when the member does not hold the role, the membership is not
    active, or the project is closed.
    """
    membership = _lock_membership_for_role_change(actor, membership, role)
    if role == Role.PROJECT_ADMIN and membership.user_id == membership.project.owner_id:
        raise ValidationError("The owner keeps the project administrator role.")
    deleted, _ = membership.roles.filter(role=role).delete()
    if not deleted:
        raise ValidationError(f"{membership.user} does not have the {role} role.")
    # Step 1.7 adds the release of tasks that needed this role (release_member_tasks).
    record_event(
        EventType.ROLE_REVOKED,
        project=membership.project,
        actor=actor,
        target=membership,
        affected_user=membership.user,
        changes={"role": role, "released_task_ids": []},
    )
