import pytest
from django.contrib.messages import get_messages

from accounts.models import User

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    """PBKDF2 is slow on purpose; tests create many users and need no strong hashes."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def in_memory_file_storage(settings):
    """Tests run without the S3 server and leave no files behind."""
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    }


@pytest.fixture
def make_user(db):
    """Factory: make_user("bob") creates a user with a known password."""

    def make(username="alice", **fields):
        return User.objects.create_user(username=username, password=PASSWORD, **fields)

    return make


@pytest.fixture
def make_project(make_user):
    """Factory: a project created through the service, so it has an owner membership."""
    from projects.services import create_project

    def make(owner=None, name="Apollo"):
        return create_project(actor=owner or make_user("owner"), name=name)

    return make


@pytest.fixture
def add_member(db):
    """Factory: add_member(project, user, *roles) creates an active membership directly."""
    from django.utils import timezone

    from projects.models import ProjectMembership
    from projects.services import next_member_number

    def add(project, user, *roles):
        membership = ProjectMembership.objects.create(
            project=project,
            user=user,
            number=next_member_number(project),
            status="active",
            activated_at=timezone.now(),
        )
        for role in roles:
            membership.roles.create(role=role)
        return membership

    return add


@pytest.fixture
def post_error():
    """post_error(response): where a POST that failed with 403 or 404 went, and the errors it
    shows in the dialog (config.errors.PostErrorMiddleware)."""

    def read(response):
        return response.url, [m.message for m in get_messages(response.wsgi_request)]

    return read
