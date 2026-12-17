from django import forms
from django.contrib.auth.forms import PasswordResetForm


class RegistrationForm(forms.Form):
    username = forms.CharField(max_length=150)
    password = forms.CharField(widget=forms.PasswordInput)
    password_confirm = forms.CharField(label="Repeat password", widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") != cleaned.get("password_confirm"):
            self.add_error("password_confirm", "The passwords do not match.")
        return cleaned


class ProfileForm(forms.Form):
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)


class EmailForm(forms.Form):
    email = forms.EmailField(required=False, help_text="Leave empty to remove the email.")


class EmailPreferencesForm(forms.Form):
    # Field names match the User switches (notifications.models.PREFERENCE_FIELDS).
    notify_invitations = forms.BooleanField(required=False, label="Invitations to projects")
    notify_assignments = forms.BooleanField(required=False, label="Tasks assigned to me")
    notify_rework = forms.BooleanField(required=False, label="My tasks returned to rework")
    notify_testing = forms.BooleanField(required=False, label="Tasks sent to me for testing")
    notify_comments = forms.BooleanField(
        required=False, label="New comments on tasks I follow or am assigned to"
    )
    notify_member_left = forms.BooleanField(
        required=False, label="Members leaving my projects (administrators)"
    )


class VerifiedEmailPasswordResetForm(PasswordResetForm):
    """Django's reset form that sends links only to verified emails."""

    def get_users(self, email):
        # An unverified address may belong to someone else, so it must not get reset links.
        return (user for user in super().get_users(email) if user.email_verified_at)
