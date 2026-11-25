# venv and pip

**venv** creates an isolated folder with its own Python and packages, so this project's Django version cannot conflict with other projects. **pip** installs packages into it.

## In this project

- The environment lives in `.venv/` (ignored by git).
- [requirements.txt](../../../../requirements.txt) pins exact versions (`Django==6.1.3`), so every machine installs the same code. Development tools (pytest, Ruff) are in the same file under a comment.
- Commands call the tools from the venv directly, for example `.\.venv\Scripts\pytest`, so activation is not required.

## Commands

```powershell
python -m venv .venv                              # create
.\.venv\Scripts\pip install -r requirements.txt   # install pinned versions
.\.venv\Scripts\pip list --outdated               # see what could be upgraded
```

Upgrade one package at a time and run the tests after each upgrade ([Architecture](../../../architecture.md#development-environment)).

`psycopg[binary]` means "psycopg with the `binary` extra": a prebuilt version that does not need PostgreSQL client libraries installed on Windows.
