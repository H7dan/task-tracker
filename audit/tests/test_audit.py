import pytest

from audit.models import AuditEvent
from audit.services import record_event

pytestmark = pytest.mark.django_db


@pytest.fixture
def event(make_project):
    project = make_project()
    return AuditEvent.objects.get(project=project)


def test_record_event_derives_target_from_object(make_project, make_user):
    project = make_project()
    member = project.memberships.get()

    event = record_event(
        AuditEvent.EventType.ROLE_ASSIGNED,
        project=project,
        actor=project.owner,
        target=member,
        affected_user=member.user,
        changes={"role": "developer"},
    )

    event.refresh_from_db()
    assert event.target_type == "projects.projectmembership"
    assert event.target_id == member.pk
    assert event.changes == {"role": "developer"}


def test_saved_event_cannot_be_changed(event):
    event.changes = {"forged": True}
    with pytest.raises(TypeError):
        event.save()


def test_event_cannot_be_deleted(event):
    with pytest.raises(TypeError):
        event.delete()


@pytest.mark.parametrize(
    "bulk_action",
    [
        lambda qs: qs.update(changes={}),
        lambda qs: qs.bulk_update(list(qs), ["changes"]),
        lambda qs: qs.delete(),
    ],
    ids=["update", "bulk_update", "delete"],
)
def test_bulk_operations_are_blocked(event, bulk_action):
    with pytest.raises(TypeError):
        bulk_action(AuditEvent.objects.all())
    assert AuditEvent.objects.filter(pk=event.pk, changes=event.changes).exists()
