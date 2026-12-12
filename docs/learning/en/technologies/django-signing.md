# Signed Tokens

`django.core.signing` turns data into a string that anyone can read but nobody can change without `SECRET_KEY`. The project uses it for email verification links; the rule itself is in [Architecture](../../../architecture.md#email).

## How it works

```python
token = signing.dumps({"user_id": 7, "email": "a@example.com"}, salt="accounts.verify_email")
data = signing.loads(token, salt="accounts.verify_email", max_age=timedelta(days=3))
```

`dumps()` produces `<data>:<timestamp>:<signature>`:

- **data** is the JSON in URL-safe base64. It is **not encrypted**: decoding it shows the user ID and email. Never put secrets into it.
- **timestamp** is the creation time.
- **signature** is an HMAC: a hash of data and timestamp computed with `SECRET_KEY`. Changing one character of the data makes the signature wrong, and without the key a new signature cannot be computed.

`loads()` recomputes the signature, then checks the age:

| Exception | When |
|---|---|
| `SignatureExpired` | The signature is right, but the token is older than `max_age` |
| `BadSignature` | The token was changed, made with another key, or made with another salt |

`SignatureExpired` is a subclass of `BadSignature`, so it must be caught first.

## Salt

A **salt** here is a label mixed into the signature. A token signed for another purpose (another salt, or none) does not pass `loads()` with `salt="accounts.verify_email"`. Without a salt, any signed value the site ever hands out with the same structure could be replayed as a verification link.

## Why the email is inside the token

[verify_email()](../../../../accounts/services.py) compares the token's email with the user's current email. If the user changed the address after the link was sent, the old link stops working, so an old address cannot be confirmed by mistake.

## Why not a table of tokens

A signed token needs no database row, no cleanup of old tokens, and no extra migration. The cost: a token cannot be cancelled one by one before it expires. Here that is acceptable, because changing the email already makes old links useless.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/signing/
