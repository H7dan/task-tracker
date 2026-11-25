"""Public account codes in the form XXXXX-XXXXX, used to find a user for invitations."""

import secrets

# No I, L, O, 0, 1: they are easy to confuse when a code is read aloud or retyped.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
HALF_LENGTH = 5


def generate_account_code():
    # secrets, not random: codes must not be predictable from previous ones.
    chars = "".join(secrets.choice(ALPHABET) for _ in range(HALF_LENGTH * 2))
    return f"{chars[:HALF_LENGTH]}-{chars[HALF_LENGTH:]}"


def normalize_account_code(value):
    """Return user input in the stored form; the result is not guaranteed to be a valid code."""
    code = value.strip().upper()
    if len(code) == HALF_LENGTH * 2 and "-" not in code:
        code = f"{code[:HALF_LENGTH]}-{code[HALF_LENGTH:]}"
    return code
