# QuerySet

**QuerySet** — запрос к базе данных, собранный на Python: `Project.objects.filter(name="Apollo")`. Это основной способ читать данные в Django.

## Ленивое выполнение

Создание QuerySet ничего не выполняет. SQL отправляется только когда нужен результат: в цикле `for`, в `list()`, `.exists()`, `.first()` или в цикле шаблона. Поэтому запрос можно строить по шагам:

```python
projects = member_projects(request.user)  # запроса ещё нет
projects = projects.order_by("name")  # всё ещё нет
for project in projects:
    ...  # один запрос здесь
```

## Фильтрация через связи

Два подчёркивания переходят по связи в другую таблицу ([projects/selectors.py](../../../../projects/selectors.py)):

```python
Project.objects.filter(memberships__user=user, memberships__status="active")
```

Читается так: «проекты, у которых есть членство с пользователем `user` и статусом `active`». Django сам добавит SQL `JOIN`. Оба условия в одном `filter()` относятся к **одному и тому же** членству — это и нужно.

## Queryset как слой безопасности

Виды загружают проект так ([projects/views.py](../../../../projects/views.py)):

```python
get_object_or_404(member_projects(request.user), pk=project_id)
```

Проекта, где пользователь не активный участник, в этом queryset просто нет, поэтому ответ — 404. Забытая проверка прав в одном виде не раскроет проект, если каждый вид начинает с этого queryset. Правило — в [Architecture](../../../architecture.md#permission-enforcement).

## Как избежать N+1 запросов

Страница участников показывает имя и роли каждого. Простой цикл делает один запрос за списком и ещё два **на каждого участника** (пользователь и роли): N+1 запросов.

```python
project.memberships.select_related("user").prefetch_related("roles")
```

- `select_related("user")` добавляет `JOIN`, и пользователь приходит в том же запросе. Работает для связей, ведущих к одному объекту (`ForeignKey`).
- `prefetch_related("roles")` делает один дополнительный запрос за ролями всех участников сразу и раскладывает их по объектам. Работает для связей, ведущих ко многим объектам.

После этого `membership.roles.all()` берёт уже загруженные данные. Новый `.filter()` на нём снова пойдёт в базу.

### Проверка целой страницы

N+1 часто возвращается через шаблон: новая колонка читает `task.assignee.first_name`, а запрос списка исполнителя не загружает. [config/test_queries.py](../../../../config/test_queries.py) проверяет каждую страницу со списком строк. Он считает запросы страницы через `CaptureQueriesContext` из Django, добавляет ещё по три строки каждого вида, который показывает страница, и считает снова: два числа должны совпасть. Сравнение двух чисел вместо одного зафиксированного оставляет тест верным, когда у страницы появляется запрос, не зависящий от строк, например новая проверка прав пользователя.

Тест, который ни разу не падал, мало что доказывает, поэтому в этом шаге на минуту убрали `select_related("assignee")` из списка задач и `prefetch_related("roles")` со страницы участников: тест упал для обеих страниц и снова прошёл, когда их вернули.

## Сортировка по смыслу: `Case` и `When`

`order_by("priority")` сортирует сохранённые коды по алфавиту: `critical`, `high`, `low`, `medium`. Чтобы сортировать по важности, запрос назначает каждому значению число и сортирует по числу ([tasks/selectors.py](../../../../tasks/selectors.py)):

```python
def _rank(field, values):
    return Case(*(When(**{field: value}, then=Value(i)) for i, value in enumerate(values)))


_rank("priority", ["low", "medium", "high", "critical"])
# SQL: CASE WHEN priority = 'low' THEN 0 WHEN priority = 'medium' THEN 1 ... END
```

`Case` — это SQL-конструкция «если … то …» внутри запроса. Тот же хелпер сортирует статусы в порядке workflow, потому что `Task.Status.values` перечисляет их от Draft до Closed.

## Пустые значения при сортировке: `nulls_last`

PostgreSQL ставит `NULL` **после** остальных значений при сортировке по возрастанию и **перед** ними при сортировке по убыванию. Чтобы задачи без срока были в конце в обоих направлениях, выражение говорит это явно:

```python
F("due_date").asc(nulls_last=True)
F("due_date").desc(nulls_last=True)
```

Пустое название — это пустая строка `""`, а не `NULL`, поэтому оно оказалось бы первым. `NullIf("title", Value(""))` превращает `""` в `NULL` внутри запроса, и `nulls_last` переносит его в конец.

Последний ключ сортировки — всегда `pk`. Без уникального последнего ключа строки с равными значениями могут приходить в любом порядке, и задача может попасть на две страницы или ни на одну (см. [Пагинация](django-pagination.md)).

## Значение из другой таблицы для каждой строки: `Subquery` и `OuterRef`

Для сортировки задач по исполнителю нужен номер участника исполнителя. Он хранится в `ProjectMembership`, а не в `Task` или `User`. Подзапрос читает его для каждой строки задачи:

```python
Subquery(
    ProjectMembership.objects.filter(project=OuterRef("project"), user=OuterRef("assignee")).values(
        "number"
    )
)
```

`OuterRef("project")` означает «столбец `project` внешней строки», то есть сортируемой задачи. `.values("number")` заставляет подзапрос вернуть один столбец. Строк он тоже должен вернуть не больше одной, и это гарантирует уникальная пара `(project, user)`. Такое выражение можно использовать в `order_by`, `annotate` или `filter`, как обычное поле. См. `SORTS` в [tasks/selectors.py](../../../../tasks/selectors.py).

## Одна связанная строка на объект: `Prefetch` со срезом

Маркеру освобождения нужно только **последнее** подходящее событие аудита каждой задачи. `prefetch_related("audit_events")` загрузил бы все события всех задач. Объект `Prefetch` с отфильтрованным, отсортированным и обрезанным queryset загружает по одному на задачу:

```python
tasks.prefetch_related(
    Prefetch(
        "audit_events", queryset=events.order_by("-created_at")[:1], to_attr="_assignee_events"
    )
)
```

Django превращает срез в оконную функцию (`ROW_NUMBER() OVER (PARTITION BY task_id …)`), поэтому это по-прежнему **один** дополнительный запрос на всю страницу. `to_attr` сохраняет результат обычным списком в каждой задаче. Тест считает запросы фикстурой `django_assert_num_queries` из pytest-django, так что изменение, которое вернёт N+1, его уронит.

## Свой QuerySet и менеджер

`Model.objects` — это **менеджер** (manager): объект, который создаёт QuerySet. Модели можно дать свой класс QuerySet ([audit/models.py](../../../../audit/models.py)):

```python
class AuditEventQuerySet(models.QuerySet):
    def delete(self):
        raise TypeError(APPEND_ONLY)


class AuditEvent(models.Model):
    objects = AuditEventQuerySet.as_manager()
```

Зачем: `queryset.update(...)`, `bulk_update()` и `queryset.delete()` отправляют один SQL-запрос на много строк и **никогда не вызывают** `Model.save()` или `Model.delete()`. Если закрыть только методы модели, эти двери останутся открытыми — включая массовое действие «удалить выбранные» в Django Admin.

Это защищает только от ошибок в коде на Python. Прямой SQL-запрос всё ещё может изменить таблицу; от этого защитили бы только права в самой базе.

## Создать один раз: `get_or_create`

`Model.objects.get_or_create(task=task, user=user)` возвращает `(объект, created)`: существующую строку или новую, если её нет. Он нужен там, где повтор действия не должен давать ошибку, например при второй подписке на задачу или втором комментарии ([comments/services.py](../../../../comments/services.py)).

Между его `SELECT` и `INSERT` другой запрос может создать такую же строку. Тогда уникальное ограничение базы выбросит `IntegrityError`, и `get_or_create` прочитает строку заново, поэтому без уникального ограничения могли бы появиться две строки. Здесь такие запросы вдобавок ставит в очередь блокировка задачи.

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/db/queries/
- https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-related
- https://docs.djangoproject.com/en/6.1/topics/db/managers/
- https://docs.djangoproject.com/en/6.1/ref/models/conditional-expressions/
- https://docs.djangoproject.com/en/6.1/ref/models/querysets/#prefetch-objects
