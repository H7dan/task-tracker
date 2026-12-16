from django import forms

from .models import MembershipRole, Project
from .selectors import member_directory, role_holders


class MemberChoiceField(forms.ModelChoiceField):
    """A choice of project members, labeled as on every project page: name or "Member N"."""

    def __init__(self, queryset, *, project, **kwargs):
        super().__init__(queryset, **kwargs)
        self.members = member_directory(project)

    def label_from_instance(self, user):
        return self.members[user.pk].label


class ProjectForm(forms.Form):
    name = forms.CharField(max_length=Project._meta.get_field("name").max_length)
    description = forms.CharField(widget=forms.Textarea, required=False)


class RolesForm(forms.Form):
    # Unchecked boxes are not sent, so an empty list means "no roles".
    roles = forms.MultipleChoiceField(
        choices=MembershipRole.Role.choices,
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )


class InviteForm(forms.Form):
    # Normalization and lookup happen in the service; the form only limits the length.
    account_code = forms.CharField(max_length=20, label="Account code")


class TransferForm(forms.Form):
    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        # Only another active project administrator can become the owner.
        self.fields["new_owner"] = MemberChoiceField(
            role_holders(project, MembershipRole.Role.PROJECT_ADMIN).exclude(pk=project.owner_id),
            project=project,
            label="New owner",
        )
