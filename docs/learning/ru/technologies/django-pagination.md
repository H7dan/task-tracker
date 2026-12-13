# Пагинация

Список из тысяч строк долго грузится и неудобен для чтения, поэтому длинные списки делят на страницы. [Pages](../../../low-level/phase-1/pages.md) фиксирует размер страницы: 50.

## `Paginator`

```python
from django.core.paginator import Paginator

page = Paginator(tasks, 50).get_page(request.GET.get("page"))
```

- `Paginator(queryset, 50)` не загружает строки. Он выполняет один запрос `COUNT(*)`, чтобы узнать число страниц.
- `get_page(number)` добавляет к запросу `LIMIT 50 OFFSET …` и возвращает `Page`. Он прощает плохой ввод: отсутствующий или нечисловой `?page=` даёт первую страницу, а номер за концом — последнюю. (`page(number)` в таких случаях выбрасывает ошибку.)
- `Page` в шаблоне ведёт себя как список (`{% for task in page %}`) и знает соседей: `has_next`, `next_page_number`, `has_other_pages` и `paginator.num_pages`.

## Устойчивый порядок

`OFFSET` работает только при фиксированном порядке; без него база может вернуть строки в любом порядке, и строка окажется на двух страницах или ни на одной. `Task.Meta.ordering = ["-assigned_at"]` задаёт порядок каждому запросу задач. См. [tasks/views.py](../../../../tasks/views.py) и [task_list.html](../../../../tasks/templates/tasks/task_list.html).

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/pagination/
