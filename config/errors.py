"""How errors reach the user: one place for the whole site (Architecture: Error handling)."""

from urllib.parse import urlsplit

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse
from django.utils.http import url_has_allowed_host_and_scheme

from projects.selectors import member_projects

# The same text for a missing and a foreign record, so neither reveals that a record exists.
PERMISSION_DENIED = "You do not have permission to perform this action."
NOT_FOUND = "This item does not exist, or you do not have access to it."


class PostErrorMiddleware:
    """After a form or an action button (POST), PermissionDenied and Http404 return to the page
    with the error in the dialog instead of replacing it with the 403 or 404 page. Opening a
    page (GET) keeps those pages, and unexpected errors keep the 500 page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if request.method != "POST":
            return None
        if isinstance(exception, PermissionDenied):
            messages.error(request, PERMISSION_DENIED)
        elif isinstance(exception, Http404):
            messages.error(request, NOT_FOUND)
        else:
            return None  # Django renders the 500 page and logs the error
        return redirect(_return_url(request))


def _return_url(request):
    """The page the POST came from, if the user can still open it; else the project list.

    The browser sends that page in the Referer header. A header can be forged, so only a page
    of this site is accepted, and only its path and query are kept.
    """
    project_list = reverse("project_list")
    referer = request.headers.get("Referer", "")
    if not url_has_allowed_host_and_scheme(
        referer, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return project_list
    url = urlsplit(referer)
    try:
        parameters = resolve(url.path).kwargs
    except Resolver404:
        return project_list
    project_id = parameters.get("project_id")
    if project_id is not None and not (
        request.user.is_authenticated
        and member_projects(request.user).filter(pk=project_id).exists()
    ):
        return project_list
    if url.path != request.path:
        return f"{url.path}?{url.query}" if url.query else url.path
    # A form page posted to itself, so opening it would fail the same way: go to its task
    # or project, which a member can still open.
    if "task_id" in parameters:
        return reverse("task_detail", args=[project_id, parameters["task_id"]])
    if project_id is not None:
        return reverse("project_detail", args=[project_id])
    return project_list


def show_error(request, error, form=None):
    """Show a ValidationError raised by a service or a check in a view.

    Every message opens in the error dialog (base.html). A page with a form is rendered again
    by its view, so the typed values stay; only errors keyed by a field of the form, such as a
    taken username, stay under that field.
    """
    if form is not None and hasattr(error, "error_dict"):
        form.add_error(None, error)
        return
    for message in error.messages:
        messages.error(request, message)


def split_messages(request):
    """Context processor: errors go to the error dialog, other messages to the banner."""
    current = list(messages.get_messages(request))
    return {
        "error_messages": [m for m in current if m.level == messages.ERROR],
        "banner_messages": [m for m in current if m.level != messages.ERROR],
    }
