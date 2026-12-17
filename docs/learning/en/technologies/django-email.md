# Sending Email

The email rules (what is sent and when) are in [Architecture](../../../architecture.md#email). This note explains the mechanics.

## Sending

```python
body = render_to_string("accounts/emails/verify_email.txt", {"user": user, "url": url, "days": 3})
send_mail("Confirm your email", body, None, [user.email])
```

- `render_to_string()` renders a template to a string, the same way pages are rendered.
- `send_mail(subject, body, from_email, recipients)`: `None` as the sender means `DEFAULT_FROM_EMAIL` from settings.
- The link must be absolute (`http://…/accounts/verify-email/…/`), because it is opened from a mail program. The service has no request to take the domain from, so it uses the `SITE_URL` setting. Django's password reset view does have a request and takes the domain from it.

## Backends

A **backend** decides where a message actually goes. Django 6.1 configures it with `MAILERS` (see [step 1.1](../steps/1.1-project-skeleton.md#email-setting)):

| Backend | Where messages go | Used in |
|---|---|---|
| `console.EmailBackend` | Printed in the `runserver` terminal | Development |
| `locmem.EmailBackend` | A Python list `django.core.mail.outbox` | Tests (switched on automatically) |
| SMTP | A real mail provider | Production (Phase 3) |

## Sending after commit

```python
actor.save(update_fields=["email", "email_verified_at"])
transaction.on_commit(lambda: send_verification_email(actor))
```

`transaction.on_commit()` delays a function until the current transaction is committed. If something later in the same transaction fails and everything is rolled back, the function never runs, so no email describes a change that did not happen. An email cannot be "unsent"; a database change can be rolled back. Outside a transaction the function runs immediately.

`lambda: …` creates a small function without a name. It is needed because `on_commit` expects a function to call later, not the result of calling it now.

## Testing email

- The `mailoutbox` fixture gives the list of sent messages; it is empty at the start of each test.
- In tests every test runs inside a transaction that is never committed, so `on_commit` functions would never run. The `django_capture_on_commit_callbacks(execute=True)` fixture runs them when its `with` block ends. With `execute=False` it only collects them, which lets a test check that nothing was sent before the commit.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/email/
- https://docs.djangoproject.com/en/6.1/topics/db/transactions/#performing-actions-after-commit
