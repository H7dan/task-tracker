# Ruff

Ruff is two tools in one:

- a **linter**: it reads code without running it and reports likely bugs and style problems;
- a **formatter**: it rewrites code into one consistent layout, so formatting is never discussed in review.

## Configuration

[pyproject.toml](../../../../pyproject.toml):

| Option | Meaning |
|---|---|
| `line-length = 100` | Maximum line length for the formatter |
| `target-version = "py313"` | Suggestions may use Python 3.13 syntax |
| `extend-exclude = ["*/migrations/*"]` | Generated migrations are not checked |
| `extend-select = ["I", "UP", "B", "DJ"]` | Rule groups enabled in full on top of the defaults |
| `ignore = ["RUF012"]` | One default rule switched off |

Ruff's default rule set is broad: it includes several hundred rules from many groups, for example `F` (undefined names, unused imports), `RUF` (Ruff's own rules), and parts of the groups below. `extend-select` makes sure these groups are enabled completely:

- `I` — import sorting: standard library, third-party, then project imports, in separate blocks;
- `UP` (pyupgrade) — replaces outdated syntax with modern equivalents;
- `B` (bugbear) — common bug patterns, such as a mutable default argument `def f(x=[])`;
- `DJ` — Django-specific checks, such as `null=True` on a text field.

`RUF012` asks to annotate mutable class attributes such as lists. Django declares `Meta.constraints` and `REQUIRED_FIELDS` exactly this way by design, so the rule would only produce noise.

To see every enabled rule: `ruff check --show-settings accounts/models.py` and look for `linter.rules.enabled`.

## Commands

```powershell
.\.venv\Scripts\ruff check .            # report problems
.\.venv\Scripts\ruff check . --fix      # fix what can be fixed safely
.\.venv\Scripts\ruff format .           # reformat files
.\.venv\Scripts\ruff format --check .   # only report files that would change
.\.venv\Scripts\ruff rule B006          # explain one rule
```

`ruff format` also formats ` ```python ` code blocks inside Markdown files, so code examples in the documentation follow the same style and are checked by `ruff format --check .`.

Each reported problem has a code such as `F401`. `ruff rule <code>` explains why it matters and how to fix it.

To silence a rule on one line, add `# noqa: <code>` with a comment explaining why. Use it rarely: a rule that is silenced often should be discussed and disabled in the configuration instead.

## Further reading

- https://docs.astral.sh/ruff/
