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

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/db/queries/
- https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-related
- https://docs.djangoproject.com/en/6.1/topics/db/managers/
