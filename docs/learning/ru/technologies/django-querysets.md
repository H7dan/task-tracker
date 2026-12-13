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

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/db/queries/
- https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-related
- https://docs.djangoproject.com/en/6.1/topics/db/managers/
