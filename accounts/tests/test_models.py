import re

import pytest
from django.db import IntegrityError
from django.utils import timezone

from accounts.account_codes import ALPHABET, generate_account_code, normalize_account_code
from accounts.models import User

CODE_PATTERN = re.compile(rf"^[{ALPHABET}]{{5}}-[{ALPHABET}]{{5}}$")


def test_generated_code_uses_format_and_unambiguous_alphabet():
    for _ in range(200):
        assert CODE_PATTERN.match(generate_account_code())


@pytest.mark.parametrize(
    "raw",
    ["ABCDE-FGHJK", "abcde-fghjk", "  abcdefghjk ", "ABCDEFGHJK"],
)
def test_normalize_account_code(raw):
    assert normalize_account_code(raw) == "ABCDE-FGHJK"


@pytest.mark.django_db
def test_new_user_gets_account_code():
    user = User.objects.create_user(username="alice", password="x")
    assert CODE_PATTERN.match(user.account_code)


@pytest.mark.django_db
def test_verified_email_cannot_be_empty():
    with pytest.raises(IntegrityError):
        User.objects.create_user(username="bob", password="x", email_verified_at=timezone.now())
