# Models and Relations

A **model** is a Python class that describes one database table: each attribute is a column. [Custom user model](custom-user-model.md) covers field options (`null`, `blank`), a single-table constraint, and an index. This note covers what step 1.3 adds: links between tables, fixed choices, constraints over several columns, and JSON data.

## `ForeignKey`: a link to another table

[projects/models.py](../../../../projects/models.py):

```python
class ProjectMembership(models.Model):
    project = models.ForeignKey(Project, models.PROTECT, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="project_memberships"
    )
```

- In the database this becomes a column `project_id` holding the project's `id`, plus a **foreign key constraint**: PostgreSQL refuses an `id` that does not exist.
- In Python `membership.project` loads the `Project` object, and `membership.project_id` gives the raw number without a query.
- A model can be named as a string, `"projects.Project"`, when importing it would create a circular import. [audit/models.py](../../../../audit/models.py) does this.

### `on_delete`: what happens when the linked row is deleted

| Value | Effect | Used for |
|---|---|---|
| `PROTECT` | Deletion fails with `ProtectedError` while links exist | Domain records: projects, memberships, events are never deleted |
| `CASCADE` | Linked rows are deleted too | `MembershipRole`: a role row has no meaning without its membership |
| `SET_NULL` | The link becomes `NULL` | Not used in this project |

`PROTECT` turns "we never delete" from a promise into a rule the database enforces.

### `related_name`: the reverse direction

`ForeignKey` also adds an attribute on the other side: `project.memberships.all()` returns the project's memberships. `related_name` names it; without it Django would use `projectmembership_set`.

When two fields point to the same model, their reverse names must differ. `AuditEvent` has `actor` and `affected_user`, both pointing to `User`. Nobody needs "all events where I am an actor" as an attribute on a user, so both use `related_name="+"`, which turns the reverse attribute off.

## `TextChoices`: a fixed list of values

```python
class Status(models.TextChoices):
    ACTIVE = "active"
    REMOVED = "removed"


status = models.CharField(max_length=10, choices=Status)
```

- Code writes `ProjectMembership.Status.ACTIVE` instead of the string `"active"`, so a typo is an `AttributeError` at once rather than a silent bug.
- `Status.values` lists the stored values; `Status.choices` gives `(value, label)` pairs for forms. Django builds a label from the name: `PROJECT_ADMIN` becomes "Project Admin".
- `obj.get_status_display()` returns the label.
- `choices` is checked by `full_clean()` and forms, **not** by the database. Changing the list creates a migration that changes nothing in the table.

## Constraints over several columns

```python
models.UniqueConstraint(fields=["project", "user"], name="unique_project_member")
models.CheckConstraint(
    condition=Q(status="active", removed_at__isnull=True)
    | Q(status="removed", removed_at__isnull=False),
    name="membership_status_matches_removed_at",
)
```

- `UniqueConstraint` with several fields: each **pair** appears once. Bob can be a member of many projects, but only once in each.
- `CheckConstraint` describes allowed rows. `Q(...)` is one condition, `|` means OR, and commas inside `Q` mean AND. Here an active member has no removal time, and a removed one has it.

### Conditional unique constraint

```python
models.UniqueConstraint(
    fields=["project", "user"],
    condition=Q(accepted_at__isnull=True, revoked_at__isnull=True),
    name="one_open_project_invitation",
)
```

With `condition`, uniqueness applies only to rows that match it. PostgreSQL builds a **partial unique index**: an index over just those rows. Bob may have many accepted or revoked invitations to one project, but only one open one.

The condition may use only stored values. "Not expired" depends on the current time, which an index cannot know, so expiry is checked by the service: before a new invitation it revokes the expired open one, and the index stays correct.

A check in Python can be skipped by a bug or a direct SQL query; a database constraint cannot. The project puts rules that involve one row into constraints and rules that span tables into services ([Data model](../../../data-model.md#database-constraints)).

### NULL in a check constraint

`Task` keeps `assignee` equal to `developer` in development statuses. An `F()` expression refers to another column of the same row, so `Q(assignee=F("developer"))` becomes the SQL `assignee_id = developer_id`.

SQL uses three-valued logic: a comparison with `NULL` is neither true nor false but **unknown**. `NULL = 5` is unknown, and so is `NULL = NULL`. A `CHECK` constraint rejects a row only when its condition is **false**; unknown passes. So this branch alone lets an `in_progress` task without a developer through:

```python
Q(status="in_progress", assignee__isnull=False, assignee=F("developer"))
# assignee=5, developer=NULL: TRUE AND TRUE AND UNKNOWN = UNKNOWN -> accepted
```

The fix is to require both sides of every comparison to be non-null, which turns unknown into false:

```python
Q(status="in_progress", assignee__isnull=False, developer__isnull=False, assignee=F("developer"))
```

The test for [tasks/models.py](../../../../tasks/models.py) found exactly this gap: the first version guarded only `assignee`. Test constraints with rows that must be **rejected**, not only with rows that must be accepted.

## `JSONField`

`changes = models.JSONField(default=dict)` stores a dictionary as PostgreSQL `jsonb`. Each audit event type keeps different details: a role name, old and new values, a list of IDs. A JSON column holds all of them without a separate column for each.

Always write `default=dict`, not `default={}`: one shared `{}` object would be reused by every new row.

## Model methods and properties

- `@property def is_closed(self)` reads like a field (`project.is_closed`) but is computed and not stored.
- `save()` and `delete()` can be overridden. `AuditEvent` raises an error in both to keep events append-only. `self._state.adding` is `True` only before the first save, so a new event can still be created.
- `obj._meta.label_lower` gives the model label, for example `projects.project`. `record_event()` stores it as `target_type`.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/db/models/
- https://docs.djangoproject.com/en/6.1/ref/models/fields/#foreignkey
- https://docs.djangoproject.com/en/6.1/ref/models/constraints/
