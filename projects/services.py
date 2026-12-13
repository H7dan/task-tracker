"""Project services: creation, settings, role changes, and invitations.

Each service runs inside one transaction: lock, load permissions, check, change,
record the audit event. A failed check rolls everything back.
"""

from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from accounts.services import find_user_by_account_code
from audit.models import AuditEvent
from audit.services import record_event

from .access import ensure_project_writable, require_permission
from .models import MembershipRole, Project, ProjectInvitation, ProjectMembership

Role = MembershipRole.Role
EventType = AuditEvent.EventType

CREATOR_ROLES = [Role.PROJECT_ADMIN, Role.MANAGER, Role.TASK_CREATOR]
# The expiration period is defined in docs/data-model.md (ProjectInvitation).
INVITATION_LIFETIME = timedelta(days=3)
ALREADY_INVITED = "This user already has a pending invitation to the project."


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


@transaction.atomic
def invite_member(actor, project, account_code):
    """Invite the user with this account code; requires project.manage_members.

    An expired open invitation for the same user is revoked first, with its own
    invitation.revoked event, because only one open invitation may exist per
    project and user. Raises ValidationError when no
    active account has the code, the user is already an active member or has a
    pending invitation, or the project is closed.
    """
    require_permission(actor, project, "project.manage_members")
    ensure_project_writable(project)
    user = find_user_by_account_code(account_code)
    if user is None:
        raise ValidationError("No account has this code.")
    if project.memberships.filter(user=user, status=ProjectMembership.Status.ACTIVE).exists():
        raise ValidationError(f"{user} is already a member of the project.")

    now = timezone.now()
    open_invitations = project.invitations.filter(
        user=user, accepted_at__isnull=True, revoked_at__isnull=True
    )
    if open_invitations.filter(expires_at__gt=now).exists():
        raise ValidationError(ALREADY_INVITED)
    # At most one by the constraint; recorded like a manual revocation.
    for expired in open_invitations:
        expired.revoked_at = now
        expired.save(update_fields=["revoked_at"])
        record_event(
            EventType.INVITATION_REVOKED,
            project=project,
            actor=actor,
            target=expired,
            affected_user=user,
            changes={"expires_at": expired.expires_at.isoformat()},
        )

    try:
        # A savepoint: a concurrent invitation must not break the outer transaction.
        with transaction.atomic():
            invitation = ProjectInvitation.objects.create(
                project=project, user=user, invited_by=actor, expires_at=now + INVITATION_LIFETIME
            )
    except IntegrityError:
        # Another request created an open invitation after the check above.
        raise ValidationError(ALREADY_INVITED) from None
    record_event(
        EventType.INVITATION_CREATED,
        project=project,
        actor=actor,
        target=invitation,
        affected_user=user,
        changes={"expires_at": invitation.expires_at.isoformat()},
    )
    return invitation


@transaction.atomic
def revoke_invitation(actor, invitation):
    """Revoke a pending invitation; requires project.manage_members.

    Raises ValidationError when the invitation is not pending or the project is closed.
    """
    invitation = (
        ProjectInvitation.objects.select_for_update()
        .select_related("project", "user")
        .get(pk=invitation.pk)
    )
    project = invitation.project
    require_permission(actor, project, "project.manage_members")
    ensure_project_writable(project)
    if not invitation.is_pending:
        raise ValidationError("Only a pending invitation can be revoked.")
    invitation.revoked_at = timezone.now()
    invitation.save(update_fields=["revoked_at"])
    record_event(
        EventType.INVITATION_REVOKED,
        project=project,
        actor=actor,
        target=invitation,
        affected_user=invitation.user,
        changes={"expires_at": invitation.expires_at.isoformat()},
    )


@transaction.atomic
def accept_invitation(actor, invitation):
    """Accept the actor's pending invitation and return the active membership.

    Creates a membership, or reactivates a removed one, without roles: a project
    administrator assigns them afterward. Raises PermissionDenied when the
    invitation belongs to another user, and ValidationError when it is not pending
    or the project is closed.
    """
    # Lock order: invitation, then invitee. A second acceptance of the same
    # invitation waits here and then sees accepted_at already set.
    invitation = (
        ProjectInvitation.objects.select_for_update()
        .select_related("project")
        .get(pk=invitation.pk)
    )
    actor = User.objects.select_for_update().get(pk=actor.pk)
    if invitation.user_id != actor.pk:
        raise PermissionDenied
    if not invitation.is_pending:
        raise ValidationError("This invitation is no longer valid.")
    project = invitation.project
    ensure_project_writable(project)

    now = timezone.now()
    membership = project.memberships.filter(user=actor).first()
    reactivated = membership is not None
    if membership is None:
        membership = ProjectMembership(project=project, user=actor)
    elif membership.status == ProjectMembership.Status.ACTIVE:
        raise ValidationError("You are already a member of this project.")
    membership.status = ProjectMembership.Status.ACTIVE
    membership.activated_at = now
    membership.removed_at = None
    membership.save()

    invitation.accepted_at = now
    invitation.save(update_fields=["accepted_at"])
    record_event(
        EventType.INVITATION_ACCEPTED,
        project=project,
        actor=actor,
        target=invitation,
        affected_user=actor,
    )
    record_event(
        EventType.MEMBERSHIP_ACTIVATED,
        project=project,
        actor=actor,
        target=membership,
        affected_user=actor,
        changes={"reactivated": reactivated},
    )
    return membership
