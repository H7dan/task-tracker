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


class VerifiedEmailPasswordResetForm(PasswordResetForm):
    """Django's reset form that sends links only to verified emails."""

    def get_users(self, email):
        # An unverified address may belong to someone else, so it must not get reset links.
        return (user for user in super().get_users(email) if user.email_verified_at)
