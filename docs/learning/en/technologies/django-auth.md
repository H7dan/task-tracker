# Authentication

`django.contrib.auth` provides users, password hashing, sessions, and ready views for login, logout, password change, and password reset. The project's account rules are in [Requirements](../../../requirements.md#users-and-accounts) and [Data model](../../../data-model.md#user).

## Passwords

- `user.set_password("…")` stores a **hash**: a one-way transformation with a random salt (PBKDF2 by default). The password itself is never stored, and the same password gives different hashes for different users.
- `user.check_password("…")` hashes the input the same way and compares.
- `validate_password(password, user)` runs `AUTH_PASSWORD_VALIDATORS` from settings: minimum length, not too similar to the username, not a common password, not only digits. It raises `ValidationError` with every failed rule.

## Sessions and login

`login(request, user)` stores the user ID in the session. A **session** is server-side data linked to a browser by a cookie with a random ID. On every request `AuthenticationMiddleware` reads the session and sets `request.user`. `logout` clears the session.

The registration view calls `login()` right after `register_user()`, so a new user is signed in at once.

## Settings

```python
LOGIN_URL = "login"  # where @login_required sends anonymous users
LOGIN_REDIRECT_URL = "project_list"  # where LoginView goes after success without ?next=
LOGOUT_REDIRECT_URL = "login"
```

Values are URL names, not paths. Until projects existed the profile was the landing page; since step 3.3 sign-in leads to the project list, while registration still redirects to the profile on its own, so the new user adds an email.

## Built-in views

| View | What it does |
|---|---|
| `LoginView` | Form with username and password; checks them and calls `login()` |
| `LogoutView` | POST only; clears the session |
| `PasswordChangeView` | Old password plus new one twice; requires sign-in; keeps the session alive after the change |
| `PasswordResetView` | Asks for an email and sends a link to every matching user returned by the form's `get_users()` |
| `PasswordResetConfirmView` | Opens the link, checks the token, and asks for a new password |
| `…DoneView`, `…CompleteView` | Confirmation pages |

The views are configured in [accounts/urls.py](../../../../accounts/urls.py) with our templates and the [verified-email form](django-forms.md#customizing-a-built-in-form).

## How the reset link works

The link looks like `/accounts/password-reset/<uidb64>/<token>/`:

- `uidb64` is the user ID in base64.
- `token` is made by `default_token_generator` from the user ID, a timestamp, the current password hash, and the last login time, signed with `SECRET_KEY`.

There is no token table. The token stops working when the password changes (the hash changes), after a successful login, or after `PASSWORD_RESET_TIMEOUT` (3 days by default).

The reset page always redirects to the same "sent" page, whether or not the email matched. Otherwise anyone could find out which emails have accounts.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/auth/default/
- https://docs.djangoproject.com/en/6.1/topics/auth/passwords/
