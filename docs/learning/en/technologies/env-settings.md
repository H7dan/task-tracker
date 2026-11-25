# Settings from Environment Variables

An **environment variable** is a named value that the operating system passes to a program, for example `POSTGRES_PORT=5432`. The project reads secrets and machine-specific values from them instead of writing them in the code.

## Why

- **Secrets stay out of git.** A secret key or database password committed once stays in the history forever.
- **One codebase, many environments.** Local development, tests, and production use the same `settings.py` with different values.
- This approach is known as the [Twelve-Factor App](https://12factor.net/config) config rule.

## The `.env` file

Setting many variables by hand before each start is inconvenient, so locally they are kept in a `.env` file:

- [.env.example](../../../../.env.example) is committed. It lists every variable with safe example values.
- `.env` is a copy with real values. It is listed in `.gitignore` and never committed.

`load_dotenv(BASE_DIR / ".env")` from the **python-dotenv** package reads the file and puts its values into `os.environ`. It does not overwrite variables that already exist, so a real environment variable (for example on a production server) wins over the file. If the file is missing, nothing happens; production does not need it.

## Reading values in [config/settings.py](../../../../config/settings.py)

```python
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]  # required
HOST = os.environ.get("POSTGRES_HOST", "localhost")  # optional with default
DEBUG = env_bool("DJANGO_DEBUG")  # text -> bool
ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h]
```

- `os.environ["X"]` raises `KeyError` when `X` is missing. This is used for values without a safe default: it is better to fail at start than to run with an empty secret key. This idea is called **fail fast**.
- `os.environ.get("X", default)` is used when a sensible default exists.
- Environment variables are always strings. `"false"` is a non-empty string and therefore truthy in Python, so `env_bool()` compares the text with `"1"`, `"true"`, or `"yes"`.
- `ALLOWED_HOSTS` is split by commas; the `if h` filter removes empty items, so an unset variable gives an empty list instead of `[""]`.

## Adding a new setting

1. Read it in `settings.py` with `os.environ[...]` or `os.environ.get(...)`.
2. Add it with an example value to `.env.example`.
3. Add it to your own `.env`.
4. Tell other developers, because their `.env` files do not update themselves.
