from django import forms

from .models import MembershipRole, Project
from .selectors import role_holders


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
        self.fields["new_owner"] = forms.ModelChoiceField(
            role_holders(project, MembershipRole.Role.PROJECT_ADMIN).exclude(pk=project.owner_id),
            label="New owner",
        )
