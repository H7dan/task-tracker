# pytest and pytest-django

**pytest** runs tests: functions whose names start with `test_` and that check results with plain `assert`. **pytest-django** connects pytest to Django: it loads the settings and manages a test database.

## Configuration

[pyproject.toml](../../../../pyproject.toml):

```toml
[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "config.settings"
python_files = ["tests.py", "test_*.py"]
```

- `DJANGO_SETTINGS_MODULE` tells pytest-django which settings to load.
- `python_files` says which files contain tests. Tests live in each app's `tests/` package, for example `accounts/tests/test_models.py`.

## Writing a test

```python
def test_normalize_account_code():
    assert normalize_account_code("abcdefghjk") == "ABCDEFGHJK"
```

When `assert` fails, pytest shows both values, so no special assertion methods are needed.

### Parametrize

```python
@pytest.mark.parametrize("raw", ["ABCDEFGHJK", "abcdefghjk", "  AbcdeFGHJK "])
def test_normalize_account_code(raw):
    assert normalize_account_code(raw) == "ABCDEFGHJK"
```

`parametrize` runs one test function once for each value. Each run is reported separately, so you see exactly which input fails.

### Expecting an error

```python
with pytest.raises(IntegrityError):
    User.objects.create_user(username="bob", password="x", email_verified_at=timezone.now())
```

The test passes only if the code inside raises `IntegrityError`. `IntegrityError` is what Django raises when the database rejects a row because of a constraint.

## The database in tests

- By default, a test **cannot** use the database. This keeps fast tests fast and makes database use visible.
- `@pytest.mark.django_db` allows it. The test runs inside a transaction that is rolled back at the end, so tests do not see each other's data.
- At the start, pytest-django creates a separate database `test_task_tracker` and applies all migrations; it is deleted at the end. Your development data is never touched.
- PostgreSQL must be running. If Docker is stopped, tests that need the database cannot connect. Check `docker compose ps` first when tests hang or fail with connection errors.

## Fixtures

A **fixture** is a value pytest prepares for a test: write its name as a test parameter, and pytest passes it in. Fixtures used so far:

| Fixture | Gives |
|---|---|
| `client` | A fake browser: `client.get(url)`, `client.post(url, data)`; `client.force_login(user)` signs in without a password |
| `monkeypatch` | Temporarily replaces an attribute, for example `monkeypatch.setattr(services, "generate_account_code", fake)`; restored after the test |
| `mailoutbox` | Sent emails (see [Sending email](django-email.md#testing-email)) |
| `django_capture_on_commit_callbacks` | Runs `transaction.on_commit` functions in tests (same note) |

`pytestmark = pytest.mark.django_db` at the top of a file applies the marker to every test in it.

### Your own fixtures in `conftest.py`

Fixtures defined in a `conftest.py` file are available to every test in its folder and below, without an import. The root [conftest.py](../../../../conftest.py) holds the ones several apps need.

They are **factory fixtures**: the fixture returns a function, so one test can create as many objects as it needs, each with its own arguments:

```python
@pytest.fixture
def make_user(db):
    def make(username="alice", **fields):
        return User.objects.create_user(username=username, password=PASSWORD, **fields)

    return make


def test_example(make_user):
    alice, bob = make_user("alice"), make_user("bob")
```

A fixture can use other fixtures: `make_project` takes `make_user`, and the `db` fixture gives database access like the `django_db` marker.

`make_project` creates projects through the real `create_project()` service, so test data always looks like real data: an owner with a membership and roles. `add_member` writes the membership directly: the real way to join, an invitation and its acceptance, takes two service calls and has its own tests.

### Faster tests: `settings` and the password hasher

The `settings` fixture of pytest-django changes a Django setting for one test and restores it afterwards. The root `conftest.py` uses it in an **autouse** fixture, which runs for every test without being named:

```python
@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
```

Django hashes passwords with PBKDF2, which is slow on purpose so that stolen hashes are hard to crack. Tests create hundreds of users and do not need that protection; with MD5 the whole suite runs several times faster. Production settings are not touched.

## What to test

The project's testing priorities are in [Architecture](../../../architecture.md#testing-priorities). In short: test rules whose failure would leak data or corrupt state; skip trivial tests such as "a field exists".

For a bug: first write a test that reproduces it and fails, then fix the code until the test passes. The test then guards against the bug returning.

## Test coverage

**Coverage** is the share of code lines that ran at least once while the tests ran. The `coverage` package records them; the `pytest-cov` plugin starts it from pytest with `--cov`. The settings are in `pyproject.toml`:

```toml
[tool.coverage.run]
source = ["accounts", "audit", "comments", "config", "projects", "tasks"]
omit = ["*/tests/*", "*/test_*.py", "*/migrations/*", "conftest.py"]
branch = true
```

- `source` lists the code to measure; tests and migrations are left out, because they would only raise the number.
- `branch = true` also checks that both ways of every `if` ran. In the report, `51->exit` means the jump from line 51 to the end of the function never happened.

The report lists every file with the numbers of the lines no test ran (`Missing`). Read it as a list of places to look at, not as a score: a line can run in a test that checks nothing about it, and some lines are hard to reach on purpose, such as a branch for a race that a lock already prevents. The project keeps no minimum percentage, so nobody writes a useless test to raise it.

## Commands

```powershell
.\.venv\Scripts\pytest                          # all tests
.\.venv\Scripts\pytest -v                       # with test names
.\.venv\Scripts\pytest accounts                 # one app
.\.venv\Scripts\pytest -k normalize             # tests whose name contains "normalize"
.\.venv\Scripts\pytest -x                       # stop at the first failure
.\.venv\Scripts\pytest --reuse-db               # keep the test database between runs (faster)
.\.venv\Scripts\pytest --cov                    # with the coverage report
```

## Further reading

- https://docs.pytest.org/en/stable/getting-started.html
- https://pytest-django.readthedocs.io/en/latest/
