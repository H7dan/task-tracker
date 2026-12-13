from django import forms

from .models import MembershipRole, Project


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
