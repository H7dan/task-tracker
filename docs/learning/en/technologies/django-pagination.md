# Pagination

A list with thousands of rows is slow to load and hard to read, so long lists are split into pages. [Pages](../../../low-level/phase-1/pages.md) fixes the page size at 50.

## `Paginator`

```python
from django.core.paginator import Paginator

page = Paginator(tasks, 50).get_page(request.GET.get("page"))
```

- `Paginator(queryset, 50)` does not load the rows. It runs one `COUNT(*)` query to know how many pages exist.
- `get_page(number)` adds `LIMIT 50 OFFSET …` to the query and returns a `Page`. It forgives bad input: a missing or non-numeric `?page=` gives the first page, and a number past the end gives the last page. (`page(number)` instead raises an error.)
- A `Page` behaves like a list in templates (`{% for task in page %}`) and knows its neighbors: `has_next`, `next_page_number`, `has_other_pages`, and `paginator.num_pages`.

## Stable order

`OFFSET` works only with a fixed order; without one, the database may return rows in any order, and a row could appear on two pages or on none. `Task.Meta.ordering = ["-assigned_at"]` gives every task query its order. See [tasks/views.py](../../../../tasks/views.py) and [task_list.html](../../../../tasks/templates/tasks/task_list.html).

## Page links

The Previous and Next links live in one partial, [templates/_pagination.html](../../../../templates/_pagination.html), included by the task list and the audit log. A link must keep the list's filter and sort and change only the page. The built-in tag `{% querystring %}` builds such a query string:

```django
<a href="{% querystring query page=page.next_page_number %}">Next</a>
```

Its first argument, `query`, is a dict from the view with the parameters that define the list, such as `{"filter": "my", "sort": "-priority"}`; `page=` is added to it. The result is escaped for HTML, so `&` appears as `&amp;` in the page source, and the browser reads it back as `&`.

Without an argument the tag starts from the current URL instead. That is not enough for the task list: a list opened without `?filter=` shows the default tab, and a link `?page=2` would let [task-filter.js](../../../../static/js/task-filter.js) open the filter saved in another tab. The values the view resolved name the list exactly.

## Further reading

- https://docs.djangoproject.com/en/6.1/ref/templates/builtins/#querystring
- https://docs.djangoproject.com/en/6.1/topics/pagination/
