"""The single entry point for writing audit events."""

from .models import AuditEvent


def record_event(
    event_type, project, actor, target, *, affected_user=None, changes=None, task=None
):
    """Create an audit event for a change to target.

    Call it inside the service transaction that made the change, so the event and
    the change are committed or rolled back together. Task events also pass task.
    """
    return AuditEvent.objects.create(
        event_type=event_type,
        project=project,
        task=task,
        actor=actor,
        affected_user=affected_user,
        target_type=target._meta.label_lower,
        target_id=target.pk,
        changes=changes or {},
    )
