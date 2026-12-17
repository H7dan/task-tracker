"""Site-wide error pages from templates/ (rendered when DEBUG is False), logging, and test
settings."""

import io
import logging

import pytest
from django.test import Client
from django.urls import path

from config.urls import urlpatterns as site_urlpatterns

pytestmark = pytest.mark.django_db


def broken_view(request):
    raise RuntimeError("boom")


# The site URLs plus one failing view; the error templates link to site pages by name.
urlpatterns = [path("test-broken/", broken_view), *site_urlpatterns]


def test_404_uses_site_template(client):
    response = client.get("/no-such-page/")

    assert response.status_code == 404
    assert b"Page not found" in response.content
    assert b"/static/css/site.css" in response.content


def test_403_uses_site_template(client, make_project, make_user, add_member):
    project = make_project()
    member = make_user("bob")
    add_member(project, member)
    client.force_login(member)

    # Settings need project.edit_settings, which a member without roles lacks.
    response = client.get(f"/projects/{project.pk}/settings/")

    assert response.status_code == 403
    assert b"Access denied" in response.content


@pytest.mark.urls(__name__)
def test_500_uses_site_template():
    client = Client(raise_request_exception=False)

    response = client.get("/test-broken/")

    assert response.status_code == 500
    assert b"Something went wrong" in response.content


def test_tests_use_in_memory_file_storage():
    # Guards against tests writing to the real S3 storage.
    from django.core.files.storage import InMemoryStorage, default_storage

    assert isinstance(default_storage, InMemoryStorage)


def test_csrf_failure_uses_site_template():
    client = Client(enforce_csrf_checks=True)

    response = client.post("/accounts/login/", {"username": "a", "password": "b"})

    assert response.status_code == 403
    assert b"The form has expired" in response.content


@pytest.fixture
def console_log():
    """What the console log handler writes during the test.

    The handler keeps the stderr it got at startup, which pytest does not capture per test,
    so the test swaps its stream for a buffer.
    """
    handler = logging.getLogger("django.request").handlers[0]
    buffer = io.StringIO()
    stream = handler.setStream(buffer)
    yield buffer
    handler.setStream(stream)


@pytest.mark.urls(__name__)
def test_unexpected_error_after_post_is_the_500_page():
    # Only PermissionDenied and Http404 return to the page (config.errors.PostErrorMiddleware).
    response = Client(raise_request_exception=False).post("/test-broken/")

    assert response.status_code == 500


@pytest.mark.urls(__name__)
def test_unexpected_error_is_logged(console_log):
    Client(raise_request_exception=False).get("/test-broken/")

    log = console_log.getvalue()
    assert "ERROR django.request: Internal Server Error: /test-broken/" in log
    assert "RuntimeError: boom" in log  # the traceback is in the record


def test_expected_errors_are_not_logged(client, console_log, make_project, make_user, add_member):
    project = make_project()
    member = make_user("bob")
    add_member(project, member)
    client.force_login(member)

    assert client.get("/no-such-page/").status_code == 404
    assert client.get(f"/projects/{project.pk}/settings/").status_code == 403

    assert console_log.getvalue() == ""


def test_csrf_failure_is_logged(console_log):
    Client(enforce_csrf_checks=True).post("/accounts/login/", {"username": "a", "password": "b"})

    assert "WARNING django.security.csrf: Forbidden (CSRF" in console_log.getvalue()


def test_application_warnings_are_logged(console_log):
    logging.getLogger("comments.services").warning("Storage is slow.")

    assert "WARNING comments.services: Storage is slow." in console_log.getvalue()


def test_log_records_hide_url_tokens(console_log):
    # The verification token is signed, not encrypted: it carries the user's email.
    Client(enforce_csrf_checks=True).post("/accounts/verify-email/SECRET-TOKEN/")

    log = console_log.getvalue()
    assert "Forbidden (CSRF cookie not set.): /accounts/verify-email/***/" in log
    assert "SECRET-TOKEN" not in log


@pytest.mark.parametrize(
    ("url", "masked"),
    [
        ("/accounts/password-reset/MQ/SECRET-TOKEN/?a=1", "/accounts/password-reset/***/***/?a=1"),
        # Without the last slash Django redirects to the URL with it, and runserver logs both.
        ("/accounts/verify-email/SECRET-TOKEN", "/accounts/verify-email/***"),
    ],
)
def test_server_request_lines_hide_url_tokens(console_log, url, masked):
    # runserver logs each request this way (django.core.servers.basehttp.WSGIRequestHandler).
    logging.getLogger("django.server").info('"%s" %s %s', f"GET {url} HTTP/1.1", "302", "0")

    log = console_log.getvalue()
    assert f'INFO django.server: "GET {masked} HTTP/1.1" 302 0' in log
    assert "SECRET-TOKEN" not in log


def test_messages_stay_on_the_server(client, make_user):
    # The text names the user's email; it must not travel in a cookie (docs/architecture.md).
    client.force_login(make_user(email="alice@example.com"))

    response = client.post("/accounts/profile/email/resend/")

    assert "messages" not in response.cookies
    page = client.get("/accounts/profile/")
    assert b"A confirmation link was sent to alice@example.com." in page.content


def test_log_filter_survives_a_broken_url_configuration(console_log, monkeypatch):
    # With a broken import in the URL configuration, resolve() fails with that error; the
    # filter must not raise it again from the logging call that reports it.
    def broken(path):
        raise ImportError("broken urls")

    monkeypatch.setattr("config.log_filters.resolve", broken)

    logging.getLogger("django.request").error(
        "Internal Server Error: %s", "/accounts/verify-email/SECRET-TOKEN/"
    )

    log = console_log.getvalue()
    assert "Internal Server Error: /accounts/***" in log
    assert "SECRET-TOKEN" not in log
