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

## Ссылки на страницы

Ссылки Previous и Next живут в одном фрагменте, [templates/_pagination.html](../../../../templates/_pagination.html), который подключают список задач и журнал аудита. Ссылка должна сохранить фильтр и сортировку списка и поменять только страницу. Такую строку запроса строит встроенный тег `{% querystring %}`:

```django
<a href="{% querystring query page=page.next_page_number %}">Next</a>
```

Его первый аргумент, `query`, — словарь из представления с параметрами, которые задают список, например `{"filter": "my", "sort": "-priority"}`; к нему добавляется `page=`. Результат экранирован для HTML, поэтому в исходном коде страницы `&` выглядит как `&amp;`, а браузер читает его обратно как `&`.

Без аргумента тег берёт за основу текущий URL. Для списка задач этого мало: список, открытый без `?filter=`, показывает вкладку по умолчанию, и ссылка `?page=2` позволила бы [task-filter.js](../../../../static/js/task-filter.js) открыть фильтр, сохранённый в другой вкладке. Значения, которые выбрало представление, называют список точно.

## Что почитать

- https://docs.djangoproject.com/en/6.1/ref/templates/builtins/#querystring
- https://docs.djangoproject.com/en/6.1/topics/pagination/
