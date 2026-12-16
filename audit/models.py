from django.conf import settings
from django.db import models

APPEND_ONLY = "Audit events are append-only: they cannot be changed or deleted."


class AuditEventQuerySet(models.QuerySet):
    # Bulk operations skip Model.save() and Model.delete(), so they are blocked here too,
    # including the bulk delete action in Django Admin.
    def update(self, **kwargs):
        raise TypeError(APPEND_ONLY)

    def bulk_update(self, objs, fields, batch_size=None):
        raise TypeError(APPEND_ONLY)

    def delete(self):
        raise TypeError(APPEND_ONLY)


class AuditEvent(models.Model):
    class EventType(models.TextChoices):
        # The whole Phase 1 catalog, so later steps need no migration to add a value.
        PROJECT_CREATED = "project.created"
        PROJECT_UPDATED = "project.updated"
        PROJECT_CLOSED = "project.closed"
        PROJECT_REOPENED = "project.reopened"
        PROJECT_OWNERSHIP_TRANSFERRED = "project.ownership_transferred"
        INVITATION_CREATED = "invitation.created"
        INVITATION_REVOKED = "invitation.revoked"
        INVITATION_ACCEPTED = "invitation.accepted"
        MEMBERSHIP_ACTIVATED = "membership.activated"
        MEMBERSHIP_REMOVED = "membership.removed"
        MEMBERSHIP_LEFT = "membership.left"
        ROLE_ASSIGNED = "role.assigned"
        ROLE_REVOKED = "role.revoked"
        TASK_CREATED = "task.created"
        TASK_UPDATED = "task.updated"
        TASK_ASSIGNED = "task.assigned"
        TASK_STATUS_CHANGED = "task.status_changed"
        COMMENT_CREATED = "comment.created"
        ATTACHMENT_ADDED = "attachment.added"
        ATTACHMENT_REMOVED = "attachment.removed"

    event_type = models.CharField(max_length=50, choices=EventType)
    project = models.ForeignKey("projects.Project", models.PROTECT, related_name="audit_events")
    # Set on every task event, so a task's history is one indexed query.
    task = models.ForeignKey(
        "tasks.Task", models.PROTECT, null=True, blank=True, related_name="audit_events"
    )
    # Null for system actions.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+"
    )
    affected_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+"
    )
    # A generic reference: the target may be a project, membership, invitation, or task.
    target_type = models.CharField(max_length=50)
    target_id = models.PositiveBigIntegerField()
    # Non-sensitive values that explain the event; never passwords or other secrets.
    changes = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AuditEventQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["project", "event_type", "created_at"]),
            models.Index(fields=["affected_user", "created_at"]),
            models.Index(fields=["target_type", "target_id", "created_at"]),
            models.Index(fields=["task", "created_at"]),
        ]

    def __str__(self):
        return f"{self.event_type} #{self.pk}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError(APPEND_ONLY)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError(APPEND_ONLY)
