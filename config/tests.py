"""Site-wide error pages from templates/ (rendered when DEBUG is False) and test settings."""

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
