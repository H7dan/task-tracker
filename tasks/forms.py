from django import forms

from projects.forms import MemberChoiceField
from projects.models import MembershipRole
from projects.selectors import role_holders

from .access import POOL_STATUSES
from .models import Task

Role = MembershipRole.Role
Status = Task.Status

# Pre-filled transition comments from docs/roles-and-workflow.md; the user can edit them.
DEFAULT_COMMENTS = {
    (Status.DRAFT, Status.TODO): "Task is ready for work",
    (Status.TODO, Status.IN_PROGRESS): "Work started",
    (Status.IN_PROGRESS, Status.READY_FOR_TESTING): "Work done. Where to check: ",
    (Status.READY_FOR_TESTING, Status.TESTING): "Testing started",
    (Status.TESTING, Status.PRODUCTION): "Works as planned",
    (Status.REWORK, Status.IN_PROGRESS): "Rework started",
    (Status.PRODUCTION, Status.CLOSED): "Task completed and archived",
}


def default_comment(from_status, to_status):
    """The pre-filled comment; cancellation of an active task has one text for any status."""
    if to_status == Status.CLOSED and from_status != Status.PRODUCTION:
        return "Task cancelled"
    return DEFAULT_COMMENTS.get((from_status, to_status), "")


class TaskForm(forms.Form):
    title = forms.CharField(max_length=Task._meta.get_field("title").max_length, required=False)
    description = forms.CharField(widget=forms.Textarea, required=False)
    priority = forms.ChoiceField(choices=Task.Priority.choices)
    # type="date" shows the browser's date picker, which sends YYYY-MM-DD.
    due_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )


class TransitionForm(forms.Form):
    """Comment plus the participant choices that only some transitions have."""

    comment = forms.CharField(widget=forms.Textarea)

    def __init__(self, *args, task, to_status, can_choose_pool, **kwargs):
        super().__init__(*args, **kwargs)
        project = task.project
        if to_status == Status.TODO:
            # An empty choice means the pool, so the fields are optional.
            self.fields["developer"] = MemberChoiceField(
                role_holders(project, Role.DEVELOPER),
                project=project,
                required=False,
                empty_label="Development pool",
            )
            self.fields["tester"] = MemberChoiceField(
                role_holders(project, Role.TESTER),
                project=project,
                required=False,
                empty_label="Not selected yet",
                label="Tester in advance",
            )
        if to_status == Status.READY_FOR_TESTING and can_choose_pool:
            self.fields["to_testing_pool"] = forms.BooleanField(
                required=False, label="Send to the testing pool instead of the selected tester"
            )


class AssignForm(forms.Form):
    def __init__(self, *args, task, **kwargs):
        super().__init__(*args, **kwargs)
        testing = task.status in Task.TESTING_STATUSES
        pool_allowed = task.status in POOL_STATUSES
        self.fields["user"] = MemberChoiceField(
            role_holders(task.project, Role.TESTER if testing else Role.DEVELOPER),
            project=task.project,
            required=not pool_allowed,
            # None removes the empty option: tasks in work cannot go to a pool.
            empty_label=("Testing pool" if testing else "Development pool")
            if pool_allowed
            else None,
            label="Tester" if testing else "Developer",
        )


class TesterForm(forms.Form):
    def __init__(self, *args, task, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tester"] = MemberChoiceField(
            role_holders(task.project, Role.TESTER),
            project=task.project,
            required=False,
            empty_label="No tester",
        )
