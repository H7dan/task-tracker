"""Public account codes of 10 characters, used to find a user for invitations."""

import secrets

# No I, L, O, 0, 1: they are easy to confuse when a code is read aloud or retyped.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
LENGTH = 10


def generate_account_code():
    # secrets, not random: codes must not be predictable from previous ones.
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def normalize_account_code(value):
    """Return user input in the stored form; the result is not guaranteed to be a valid code."""
    return value.strip().upper()
