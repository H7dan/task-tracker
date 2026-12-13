import re

import pytest
from django.db import IntegrityError
from django.utils import timezone

from accounts.account_codes import ALPHABET, generate_account_code, normalize_account_code
from accounts.models import User

CODE_PATTERN = re.compile(rf"^[{ALPHABET}]{{10}}$")


def test_generated_code_uses_format_and_unambiguous_alphabet():
    for _ in range(200):
        assert CODE_PATTERN.match(generate_account_code())


@pytest.mark.parametrize("raw", ["ABCDEFGHJK", "abcdefghjk", "  AbcdeFGHJK "])
def test_normalize_account_code(raw):
    assert normalize_account_code(raw) == "ABCDEFGHJK"


@pytest.mark.django_db
def test_new_user_gets_account_code():
    user = User.objects.create_user(username="alice", password="x")
    assert CODE_PATTERN.match(user.account_code)


@pytest.mark.django_db
def test_new_user_first_name_is_anonymous():
    assert User.objects.create_user(username="alice", password="x").first_name == "Anonymous"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("first", "last", "name"),
    [("Ivan", "Petrov", "Ivan Petrov"), ("Ivan", "", "Ivan"), ("", "", "Anonymous")],
)
def test_user_is_shown_by_name_and_code_never_by_login(first, last, name):
    user = User.objects.create_user(
        username="secretlogin", password="x", first_name=first, last_name=last
    )

    assert user.display_name == name
    assert str(user) == f"{name} ({user.account_code})"


@pytest.mark.django_db
def test_verified_email_cannot_be_empty():
    with pytest.raises(IntegrityError):
        User.objects.create_user(username="bob", password="x", email_verified_at=timezone.now())
