from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import views
from .forms import VerifiedEmailPasswordResetForm

# Django's views accept more methods than they need, such as PUT on a form. The check wraps
# the view, as on the project's own views, because PasswordResetConfirmView answers an invalid
# link before its own method check (Architecture: Request handling).
require_form = require_http_methods(["GET", "POST"])

# No app_name: Django's built-in auth views reverse these names without a namespace.
# Templates live under accounts/ so they never clash with Django Admin's registration/ ones.
urlpatterns = [
    path("register/", views.register, name="register"),
    path("verify-email/<str:token>/", views.verify_email, name="verify_email"),
    path(
        "login/",
        require_form(
            auth_views.LoginView.as_view(
                template_name="accounts/login.html", extra_context={"title": "Log in"}
            )
        ),
        name="login",
    ),
    path("logout/", require_POST(auth_views.LogoutView.as_view()), name="logout"),
    path(
        "password-reset/",
        require_form(
            auth_views.PasswordResetView.as_view(
                form_class=VerifiedEmailPasswordResetForm,
                template_name="form.html",
                email_template_name="accounts/emails/password_reset.txt",
                html_email_template_name="accounts/emails/password_reset.html",
                subject_template_name="accounts/emails/password_reset_subject.txt",
            )
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        require_GET(
            auth_views.PasswordResetDoneView.as_view(
                template_name="accounts/message.html",
                # Same text whether or not the email matched, so accounts cannot be probed.
                extra_context={
                    "message": "If a verified email matches, a reset link has been sent to it."
                },
            )
        ),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        require_form(
            auth_views.PasswordResetConfirmView.as_view(
                template_name="accounts/password_reset_confirm.html"
            )
        ),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        require_GET(
            auth_views.PasswordResetCompleteView.as_view(
                template_name="accounts/message.html",
                extra_context={"message": "Your password has been set. You can log in now."},
            )
        ),
        name="password_reset_complete",
    ),
    path(
        "password-change/",
        require_form(auth_views.PasswordChangeView.as_view(template_name="form.html")),
        name="password_change",
    ),
    path(
        "password-change/done/",
        require_GET(
            auth_views.PasswordChangeDoneView.as_view(
                template_name="accounts/message.html",
                extra_context={"message": "Your password has been changed."},
            )
        ),
        name="password_change_done",
    ),
    path("profile/", views.profile, name="profile"),
    path("profile/email/", views.profile_email, name="profile_email"),
    path("profile/email/resend/", views.profile_email_resend, name="profile_email_resend"),
    path("profile/notifications/", views.profile_notifications, name="profile_notifications"),
]

# Included at /invitations/ in config/urls.py: the page belongs to the account, not to a project.
invitation_urlpatterns = [
    path("", views.invitation_list, name="invitation_list"),
    path("<int:invitation_id>/accept/", views.invitation_accept, name="invitation_accept"),
]
