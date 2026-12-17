from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import (
    MinimumLengthValidator,
    get_default_password_validators,
)
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from config.errors import show_error
from projects import services as project_services
from projects.models import ProjectInvitation
from projects.selectors import pending_invitations

from . import services
from .forms import EmailForm, EmailPreferencesForm, ProfileForm, RegistrationForm


@require_http_methods(["GET", "POST"])
def register(request):
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user = services.register_user(
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password"],
            )
        except ValidationError as e:
            show_error(request, e, form)
        else:
            login(request, user)
            return redirect("profile")
    context = {"form": form, "title": "Register", "min_password_length": _min_password_length()}
    return render(request, "accounts/register.html", context)


def _min_password_length():
    # Taken from AUTH_PASSWORD_VALIDATORS so the browser check never drifts from the server.
    for validator in get_default_password_validators():
        if isinstance(validator, MinimumLengthValidator):
            return validator.min_length
    return 0


@require_http_methods(["GET", "POST"])
def verify_email(request, token):
    # GET must not verify: mail scanners open links automatically.
    if request.method == "POST":
        try:
            services.verify_email(token)
        except ValidationError as e:
            show_error(request, e)
        else:
            messages.success(request, "Your email is confirmed.")
        return redirect("profile")
    return render(request, "accounts/verify_email.html")


@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    if request.method == "GET":
        return _render_profile(request)
    profile_form = ProfileForm(request.POST)
    if profile_form.is_valid():
        services.update_profile(actor=request.user, **profile_form.cleaned_data)
        messages.success(request, "Profile saved.")
        return redirect("profile")
    return _render_profile(request, profile_form=profile_form)


@login_required
@require_POST
def profile_email(request):
    email_form = EmailForm(request.POST)
    if email_form.is_valid():
        try:
            services.set_email(actor=request.user, email=email_form.cleaned_data["email"])
        except ValidationError as e:
            show_error(request, e, email_form)
        else:
            messages.success(request, "Email saved.")
            return redirect("profile")
    return _render_profile(request, email_form=email_form)


@login_required
@require_POST
def profile_email_resend(request):
    user = request.user
    if user.email and not user.email_verified_at:
        # The email is queued in this transaction and sent after its commit.
        with transaction.atomic():
            services.send_verification_email(user)
        messages.success(request, f"A confirmation link was sent to {user.email}.")
    return redirect("profile")


@login_required
@require_POST
def profile_notifications(request):
    form = EmailPreferencesForm(request.POST)
    # Always valid: an unchecked box is simply missing from the POST and means off.
    form.is_valid()
    services.update_email_preferences(request.user, **form.cleaned_data)
    messages.success(request, "Email preferences saved.")
    return redirect("profile")


def _render_profile(request, profile_form=None, email_form=None):
    user = request.user
    preferences = {name: getattr(user, name) for name in EmailPreferencesForm.base_fields}
    context = {
        "profile_form": profile_form
        or ProfileForm(initial={"first_name": user.first_name, "last_name": user.last_name}),
        "email_form": email_form or EmailForm(initial={"email": user.email}),
        "preferences_form": EmailPreferencesForm(initial=preferences),
    }
    return render(request, "accounts/profile.html", context)


@login_required
@require_GET
def invitation_list(request):
    invitations = pending_invitations(user=request.user).select_related("project", "invited_by")
    return render(request, "accounts/invitations.html", {"invitations": invitations})


@login_required
@require_POST
def invitation_accept(request, invitation_id):
    # Only the invitee's own invitations: others get 404 and learn nothing about them.
    invitation = get_object_or_404(ProjectInvitation, pk=invitation_id, user=request.user)
    try:
        membership = project_services.accept_invitation(actor=request.user, invitation=invitation)
    except ValidationError as e:
        show_error(request, e)
        return redirect("invitation_list")
    messages.success(request, f"You have joined {membership.project}.")
    return redirect("project_detail", membership.project_id)
