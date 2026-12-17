# Custom User Model

Django ships with a ready user model: username, password hash, first and last name, email, active and staff flags, permissions. A **custom user model** is a project-owned copy of it that can get extra fields. The project's rules for users are in [Data model](../../../data-model.md#user).

## How it is built

[accounts/models.py](../../../../accounts/models.py):

```python
class User(AbstractUser):
    email = models.EmailField(blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    account_code = models.CharField(
        max_length=10, unique=True, editable=False, default=generate_account_code
    )
    REQUIRED_FIELDS = []
```

- `AbstractUser` is Django's user with all standard fields and methods (`set_password`, `check_password`, `is_authenticated`). Inheriting from it keeps everything and adds new fields.
- `email` is redefined only to drop uniqueness: several accounts may share one address.
- `email_verified_at` stores **when** the email was verified, not just whether. `NULL` means "not verified". One field gives both the flag and the date.
- `account_code` — see [step 1.1](../steps/1.1-project-skeleton.md#account-codes). `editable=False` hides the field from forms, so it cannot be changed through the admin or a form.
- `REQUIRED_FIELDS = []` — `createsuperuser` asks only for the username and password. By default it would also ask for an email.

In settings, `AUTH_USER_MODEL = "accounts.User"` tells Django and every built-in app to use this model.

To refer to the user model in other code, use `get_user_model()` or, in model fields, `settings.AUTH_USER_MODEL`, not a direct import. This keeps apps independent of where the model lives.

## Field options: `null` and `blank`

| Option | Level | Meaning |
|---|---|---|
| `null=True` | Database | The column may store `NULL` |
| `blank=True` | Forms and validation | The field may be left empty in a form |

For text fields Django stores an empty value as `""`, not `NULL`, so `email` has only `blank=True`. For dates there is no "empty string", so `email_verified_at` needs both.

## Database constraint

```python
models.CheckConstraint(
    condition=Q(email_verified_at__isnull=True) | ~Q(email=""),
    name="verified_email_not_empty",
)
```

A `CheckConstraint` is a rule enforced by PostgreSQL itself. It reads: "either the email is not verified, or the email is not empty". So a verified empty email cannot exist, even if a bug in Python code tries to save one. `Q` objects build conditions: `|` is OR, `~` is NOT.

Constraints in the database protect data from every path: forms, services, the shell, and future code.

### Unique ignoring letter case

```python
models.UniqueConstraint(
    Lower("username"),
    name="username_ci_unique",
    violation_error_message="A user with that username already exists.",
)
```

`username` already has `unique=True` from `AbstractUser`, but that compares exact strings: `Alice` and `alice` would both be allowed. This constraint is built on an **expression**, `Lower("username")`: PostgreSQL creates a unique index on the lowercased value, so the second spelling is rejected.

`full_clean()` checks model constraints too (step 1.2, [register_user()](../../../../accounts/services.py)). `violation_error_message` is what the user sees then, instead of the default "Constraint … is violated".

## Index

`models.Index(fields=["email"])` creates a database index on `email`. An index is a sorted lookup structure, like a book index: password reset searches users by email, and the index avoids scanning the whole table. `unique=True` fields such as `username` and `account_code` get an index automatically.

## Why it must come first

Many tables point to the user table with foreign keys: sessions, the admin log, permissions, and later projects and tasks. The first `migrate` creates those links. Switching to a custom model later means changing every link and moving existing data by hand. Django's documentation therefore recommends creating a custom user model at the start of every project, even when it has no extra fields yet.

## Django Admin

[accounts/admin.py](../../../../accounts/admin.py) registers `User` in Django Admin, the built-in management interface at `/admin/`.

- It extends `UserAdmin`, the built-in admin class for users that already handles password hashing and the password change form.
- `list_display` and `search_fields` add the account code to the list and search.
- `readonly_fields` shows the account code, email, and verification time without letting them be edited. An email changed here would keep its verification time, so password reset could go to an address nobody confirmed; users change it in the profile, which verifies it again.
- `fieldsets` appends an "Account" section to the standard ones.

Only users with `is_staff=True` can open the admin. Create one with `createsuperuser`.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/auth/customizing/
- https://docs.djangoproject.com/en/6.1/ref/models/constraints/
