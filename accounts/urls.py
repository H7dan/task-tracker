from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import VerifiedEmailPasswordResetForm

# No app_name: Django's built-in auth views reverse these names without a namespace.
# Templates live under accounts/ so they never clash with Django Admin's registration/ ones.
urlpatterns = [
    path("register/", views.register, name="register"),
    path("verify-email/<str:token>/", views.verify_email, name="verify_email"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html", extra_context={"title": "Log in"}
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            form_class=VerifiedEmailPasswordResetForm,
            template_name="form.html",
            email_template_name="accounts/emails/password_reset.txt",
            subject_template_name="accounts/emails/password_reset_subject.txt",
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="accounts/message.html",
            # Same text whether or not the email matched, so accounts cannot be probed.
            extra_context={
                "message": "If a verified email matches, a reset link has been sent to it."
            },
        ),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password_reset_confirm.html"
        ),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="accounts/message.html",
            extra_context={"message": "Your password has been set. You can log in now."},
        ),
        name="password_reset_complete",
    ),
    path(
        "password-change/",
        auth_views.PasswordChangeView.as_view(template_name="form.html"),
        name="password_change",
    ),
    path(
        "password-change/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name="accounts/message.html",
            extra_context={"message": "Your password has been changed."},
        ),
        name="password_change_done",
    ),
    path("profile/", views.profile, name="profile"),
    path("profile/email/", views.profile_email, name="profile_email"),
    path("profile/email/resend/", views.profile_email_resend, name="profile_email_resend"),
]

# Included at /invitations/ in config/urls.py: the page belongs to the account, not to a project.
invitation_urlpatterns = [
    path("", views.invitation_list, name="invitation_list"),
    path("<int:invitation_id>/accept/", views.invitation_accept, name="invitation_accept"),
]
