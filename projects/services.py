"""Project services: creation, settings, roles, invitations, membership end, and ownership.

Each service runs inside one transaction: lock, load permissions, check, change,
record the audit event. A failed check rolls everything back.
"""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.urls import reverse
from django.utils import timezone

from accounts.services import find_user_by_account_code
from audit.models import AuditEvent
from audit.services import record_event
from comments.models import TaskSubscription
from notifications.models import OutgoingEmail
from notifications.services import queue_email
from tasks.services import release_member_tasks

from .access import ensure_project_writable, has_role, lock_project, require_permission
from .models import MembershipRole, Project, ProjectInvitation, ProjectMembership
from .selectors import member_directory, member_label, role_holders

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
        number=1,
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
    project = lock_project(project)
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


def _lock_membership(membership):
    """Lock the project, then the membership; returns the current membership.

    The project lock makes ownership transfer wait for a member losing project_admin, and
    the other way round, so the owner is never a removed member or a non-administrator.
    """
    project = lock_project(membership.project)
    membership = (
        ProjectMembership.objects.select_for_update(of=("self",))
        .select_related("user")
        .get(pk=membership.pk)
    )
    membership.project = project
    return membership


def _lock_membership_for_role_change(actor, membership, role):
    """Shared start of assign_role and revoke_role: lock, permission, and state checks."""
    membership = _lock_membership(membership)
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
        label = member_label(membership.project, membership.user)
        raise ValidationError(f"{label} already has the {Role(role).label} role.")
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

    Tasks that needed the role are released (tasks.services.release_member_tasks).
    The owner keeps project_admin until ownership is transferred. Raises
    ValidationError when the member does not hold the role, the membership is not
    active, or the project is closed.
    """
    membership = _lock_membership_for_role_change(actor, membership, role)
    if role == Role.PROJECT_ADMIN and membership.user_id == membership.project.owner_id:
        raise ValidationError("The owner keeps the project administrator role.")
    deleted, _ = membership.roles.filter(role=role).delete()
    if not deleted:
        label = member_label(membership.project, membership.user)
        raise ValidationError(f"{label} does not have the {Role(role).label} role.")
    released = release_member_tasks(actor=actor, membership=membership, cause="role_revoked")
    record_event(
        EventType.ROLE_REVOKED,
        project=membership.project,
        actor=actor,
        target=membership,
        affected_user=membership.user,
        changes={"role": role, "released_task_ids": [task.pk for task in released]},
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
    project = lock_project(project)
    require_permission(actor, project, "project.manage_members")
    ensure_project_writable(project)
    user = find_user_by_account_code(account_code)
    if user is None:
        raise ValidationError("No account has this code.")
    if project.memberships.filter(user=user, status=ProjectMembership.Status.ACTIVE).exists():
        raise ValidationError(f"{member_label(project, user)} is already a member of the project.")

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
        # Unreachable while every invitation is created under the project lock; the
        # constraint stays the last line of defense.
        raise ValidationError(ALREADY_INVITED) from None
    record_event(
        EventType.INVITATION_CREATED,
        project=project,
        actor=actor,
        target=invitation,
        affected_user=user,
        changes={"expires_at": invitation.expires_at.isoformat()},
    )
    # The invitee is not a member yet, so the inviter is named as on the invitations page.
    queue_email(
        user,
        OutgoingEmail.Kind.INVITATION,
        f"Invitation to {project.name}",
        "projects/emails/invitation",
        {
            "inviter": actor.get_full_name(),
            "invitation": invitation,
            "url": settings.SITE_URL + reverse("invitation_list"),
        },
    )
    return invitation


@transaction.atomic
def revoke_invitation(actor, invitation):
    """Revoke a pending invitation; requires project.manage_members.

    Raises ValidationError when the invitation is not pending or the project is closed.
    """
    project = lock_project(invitation.project)
    invitation = (
        ProjectInvitation.objects.select_for_update(of=("self",))
        .select_related("user")
        .get(pk=invitation.pk)
    )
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
    # The project lock makes concurrent joins take member numbers one at a time, and
    # a second acceptance of the same invitation wait and then see accepted_at set.
    project = lock_project(invitation.project)
    invitation = ProjectInvitation.objects.select_for_update().get(pk=invitation.pk)
    if invitation.user_id != actor.pk:
        raise PermissionDenied
    if not invitation.is_pending:
        raise ValidationError("This invitation is no longer valid.")
    ensure_project_writable(project)

    now = timezone.now()
    membership = project.memberships.filter(user=actor).first()
    reactivated = membership is not None
    if membership is None:
        membership = ProjectMembership(
            project=project, user=actor, number=next_member_number(project)
        )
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


def next_member_number(project):
    """The number for a new member: one more than the largest ever given in the project.

    Removed memberships keep their rows, so their numbers are never given again. Call it
    while holding the project lock, or two joins can get the same number.
    """
    last = project.memberships.aggregate(last=Max("number"))["last"]
    return (last or 0) + 1


def _lock_project_as_owner(actor, project):
    """Shared start of the owner actions: lock the project and check ownership."""
    project = lock_project(project)
    if project.owner_id != actor.pk:
        raise PermissionDenied
    return project


@transaction.atomic
def close_project(actor, project):
    """Close the project; owner only. Raises ValidationError when it is already closed."""
    project = _lock_project_as_owner(actor, project)
    if project.is_closed:
        raise ValidationError("The project is already closed.")
    project.closed_at = timezone.now()
    project.save(update_fields=["closed_at", "updated_at"])
    record_event(EventType.PROJECT_CLOSED, project=project, actor=actor, target=project)


@transaction.atomic
def reopen_project(actor, project):
    """Reopen a closed project; owner only. The only write a closed project allows.

    Raises ValidationError when the project is not closed.
    """
    project = _lock_project_as_owner(actor, project)
    if not project.is_closed:
        raise ValidationError("The project is not closed.")
    project.closed_at = None
    project.save(update_fields=["closed_at", "updated_at"])
    record_event(EventType.PROJECT_REOPENED, project=project, actor=actor, target=project)


@transaction.atomic
def transfer_ownership(actor, project, new_owner):
    """Make another active project administrator the owner; owner only.

    The former owner keeps every role. Raises ValidationError when new_owner is the
    actor or not an active project_admin, or the project is closed.
    """
    project = _lock_project_as_owner(actor, project)
    ensure_project_writable(project)
    if new_owner.pk == actor.pk or not has_role(new_owner, project, Role.PROJECT_ADMIN):
        raise ValidationError("The new owner must be another active project administrator.")
    project.owner = new_owner
    project.save(update_fields=["owner", "updated_at"])
    record_event(
        EventType.PROJECT_OWNERSHIP_TRANSFERRED,
        project=project,
        actor=actor,
        target=project,
        affected_user=new_owner,
        changes={"from_user_id": actor.pk, "to_user_id": new_owner.pk},
    )


def _end_membership(actor, membership, event_type, cause):
    """Shared end of remove_member and leave_project; the membership is already locked.

    Sets the removed status, deletes the roles and the member's comment follows in the
    project, releases the tasks, and records the event.
    """
    if membership.status != ProjectMembership.Status.ACTIVE:
        raise ValidationError("This person is no longer a member of the project.")
    if membership.user_id == membership.project.owner_id:
        raise ValidationError("The owner stays in the project until ownership is transferred.")
    membership.status = ProjectMembership.Status.REMOVED
    membership.removed_at = timezone.now()
    membership.save(update_fields=["status", "removed_at"])
    membership.roles.all().delete()
    TaskSubscription.objects.filter(
        user=membership.user_id, task__project=membership.project_id
    ).delete()
    released = release_member_tasks(actor=actor, membership=membership, cause=cause)
    record_event(
        event_type,
        project=membership.project,
        actor=actor,
        target=membership,
        affected_user=membership.user,
        changes={"released_task_ids": [task.pk for task in released]},
    )
    return released


@transaction.atomic
def remove_member(actor, membership):
    """Remove an active member other than the owner; requires project.manage_members.

    Returns the released tasks. Raises ValidationError for the owner, an inactive
    membership, or a closed project.
    """
    membership = _lock_membership(membership)
    require_permission(actor, membership.project, "project.manage_members")
    ensure_project_writable(membership.project)
    return _end_membership(actor, membership, EventType.MEMBERSHIP_REMOVED, "removed")


@transaction.atomic
def leave_project(actor, project):
    """End the actor's own membership and email the project administrators.

    Returns the released tasks. Raises PermissionDenied for a non-member, and
    ValidationError for the owner or a closed project.
    """
    project = lock_project(project)
    membership = (
        ProjectMembership.objects.select_for_update(of=("self",))
        .select_related("user")
        .filter(project=project, user=actor, status=ProjectMembership.Status.ACTIVE)
        .first()
    )
    if membership is None:
        raise PermissionDenied
    membership.project = project
    ensure_project_writable(project)
    released = _end_membership(actor, membership, EventType.MEMBERSHIP_LEFT, "left")

    # queue_email skips administrators without a verified email.
    admins = role_holders(project, Role.PROJECT_ADMIN)
    url = settings.SITE_URL + reverse("project_members", args=[project.pk])
    member = member_directory(project)[actor.pk].label
    subject = f"{member} left {project.name}"
    template = "projects/emails/member_left"
    context = {"member": member, "project": project, "url": url}
    for admin in admins:
        queue_email(admin, OutgoingEmail.Kind.MEMBER_LEFT, subject, template, context)
    return released
