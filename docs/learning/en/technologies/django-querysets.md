# QuerySets

A **QuerySet** is a database query built in Python: `Project.objects.filter(name="Apollo")`. It is the main way to read data in Django.

## Lazy evaluation

Building a QuerySet runs nothing. SQL is sent only when the result is needed: in a `for` loop, `list()`, `.exists()`, `.first()`, or a template loop. So you can build a query step by step:

```python
projects = member_projects(request.user)  # no query yet
projects = projects.order_by("name")  # still no query
for project in projects:
    ...  # one query here
```

## Filtering across relations

Two underscores follow a link to another table ([projects/selectors.py](../../../../projects/selectors.py)):

```python
Project.objects.filter(memberships__user=user, memberships__status="active")
```

This reads: "projects that have a membership whose user is `user` and whose status is `active`". Django adds the SQL `JOIN`. Both conditions in one `filter()` apply to **the same** membership, which is what we need.

## Querysets as a security layer

Views load a project like this ([projects/views.py](../../../../projects/views.py)):

```python
get_object_or_404(member_projects(request.user), pk=project_id)
```

A project where the user is not an active member is simply not in the queryset, so the answer is 404. Forgetting a permission check in one view cannot leak a project, as long as every view starts from this queryset. The rule is in [Architecture](../../../architecture.md#permission-enforcement).

## Avoiding N+1 queries

The members page shows each member's username and roles. A plain loop runs one query for the list and then two more queries **per member** (user and roles): N+1 queries.

```python
project.memberships.select_related("user").prefetch_related("roles")
```

- `select_related("user")` adds a `JOIN`, so the user comes in the same query. It works for links that point to one object (`ForeignKey`).
- `prefetch_related("roles")` runs one extra query for the roles of all members together and attaches them. It works for links that point to many objects.

After that, `membership.roles.all()` uses the loaded data. A new `.filter()` on it would query again.

### Checking a whole page

N+1 often comes back through a template: a new column reads `task.assignee.first_name`, and the list query does not load the assignee. [config/test_queries.py](../../../../config/test_queries.py) checks every page that lists rows. It counts the page's queries with Django's `CaptureQueriesContext`, adds three more rows of every kind the page shows, and counts again: the two numbers must be equal. Comparing two counts, instead of fixing one number, keeps the test valid when a page gains a query that does not depend on the rows, such as a new check of the user's permissions.

A test that never failed proves little, so the step removed `select_related("assignee")` from the task list and `prefetch_related("roles")` from the members page for a moment: the test failed for both pages, and passed again once they were back.

## Sorting by meaning: `Case` and `When`

`order_by("priority")` sorts the stored codes alphabetically: `critical`, `high`, `low`, `medium`. To sort by importance, the query gives each value a number and sorts by the number ([tasks/selectors.py](../../../../tasks/selectors.py)):

```python
def _rank(field, values):
    return Case(*(When(**{field: value}, then=Value(i)) for i, value in enumerate(values)))


_rank("priority", ["low", "medium", "high", "critical"])
# SQL: CASE WHEN priority = 'low' THEN 0 WHEN priority = 'medium' THEN 1 ... END
```

`Case` is SQL's "if … then …" inside a query. The same helper sorts statuses in workflow order, because `Task.Status.values` lists them from Draft to Closed.

## Empty values in ordering: `nulls_last`

PostgreSQL puts `NULL` **after** other values in ascending order and **before** them in descending order. To keep tasks without a due date at the end in both directions, the expression says so explicitly:

```python
F("due_date").asc(nulls_last=True)
F("due_date").desc(nulls_last=True)
```

An empty title is the empty string `""`, not `NULL`, so it would come first. `NullIf("title", Value(""))` turns `""` into `NULL` inside the query, and `nulls_last` moves it to the end.

The last sort key is always `pk`. Without a unique last key, rows with equal values may come back in any order, and a task could appear on two pages or on none (see [Pagination](django-pagination.md)).

## A value from another table per row: `Subquery` and `OuterRef`

Sorting tasks by assignee needs the assignee's member number, which lives in `ProjectMembership`, not in `Task` or `User`. A subquery reads it for each task row:

```python
Subquery(
    ProjectMembership.objects.filter(project=OuterRef("project"), user=OuterRef("assignee")).values(
        "number"
    )
)
```

`OuterRef("project")` means "the `project` column of the outer row", here the task being sorted. `.values("number")` makes the subquery return one column; it must also return at most one row, which the unique `(project, user)` pair guarantees. The expression can be used in `order_by`, `annotate`, or `filter` like any field. See `SORTS` in [tasks/selectors.py](../../../../tasks/selectors.py).

## One related row per object: `Prefetch` with a slice

The release marker needs only the **latest** matching audit event of each task. `prefetch_related("audit_events")` would load all events of every task. A `Prefetch` object with a filtered, ordered, and sliced queryset loads one per task:

```python
tasks.prefetch_related(
    Prefetch(
        "audit_events", queryset=events.order_by("-created_at")[:1], to_attr="_assignee_events"
    )
)
```

Django turns the slice into a window function (`ROW_NUMBER() OVER (PARTITION BY task_id …)`), so it is still **one** extra query for the whole page. `to_attr` stores the result as a plain list on each task. A test counts the queries with pytest-django's `django_assert_num_queries` fixture, so a change that brings back N+1 fails.

## Custom QuerySet and manager

`Model.objects` is a **manager**: the object that creates QuerySets. You can give a model your own QuerySet class ([audit/models.py](../../../../audit/models.py)):

```python
class AuditEventQuerySet(models.QuerySet):
    def delete(self):
        raise TypeError(APPEND_ONLY)


class AuditEvent(models.Model):
    objects = AuditEventQuerySet.as_manager()
```

Why this is needed: `queryset.update(...)`, `bulk_update()`, and `queryset.delete()` send one SQL statement for many rows and **never call** `Model.save()` or `Model.delete()`. Blocking only the model methods would leave these doors open, including the bulk "delete selected" action in Django Admin.

This protects only against mistakes in Python code. A direct SQL statement can still change the table; protecting against that would need database permissions.

## Create once: `get_or_create`

`Model.objects.get_or_create(task=task, user=user)` returns `(object, created)`: the existing row, or a new one when there is none. It is used where repeating an action must not fail, such as following a task twice or writing a second comment ([comments/services.py](../../../../comments/services.py)).

Between its `SELECT` and `INSERT` another request may create the same row. Then the database's unique constraint raises `IntegrityError`, and `get_or_create` reads the row again, so without a unique constraint two rows could appear. Here the task lock also queues such requests.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/db/queries/
- https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-related
- https://docs.djangoproject.com/en/6.1/topics/db/managers/
- https://docs.djangoproject.com/en/6.1/ref/models/conditional-expressions/
- https://docs.djangoproject.com/en/6.1/ref/models/querysets/#prefetch-objects
