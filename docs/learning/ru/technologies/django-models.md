# Модели и связи

**Модель** — класс Python, который описывает одну таблицу базы данных: каждый атрибут — это столбец. В заметке [Своя модель пользователя](custom-user-model.md) разобраны параметры полей (`null`, `blank`), ограничение одной таблицы и индекс. Здесь — то, что добавил шаг 1.3: связи между таблицами, фиксированные варианты значений, ограничения на несколько столбцов и данные в JSON.

## `ForeignKey`: ссылка на другую таблицу

[projects/models.py](../../../../projects/models.py):

```python
class ProjectMembership(models.Model):
    project = models.ForeignKey(Project, models.PROTECT, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="project_memberships"
    )
```

- В базе появляется столбец `project_id` с `id` проекта и **ограничение внешнего ключа** (foreign key constraint): PostgreSQL не примет `id`, которого не существует.
- В Python `membership.project` загружает объект `Project`, а `membership.project_id` даёт само число без запроса.
- Модель можно указать строкой, `"projects.Project"`, если импорт создал бы циклическую зависимость. Так сделано в [audit/models.py](../../../../audit/models.py).

### `on_delete`: что происходит при удалении связанной строки

| Значение | Что делает | Где используется |
|---|---|---|
| `PROTECT` | Удаление падает с `ProtectedError`, пока есть ссылки | Доменные записи: проекты, членства, события никогда не удаляются |
| `CASCADE` | Связанные строки удаляются тоже | `MembershipRole`: строка роли без членства не имеет смысла |
| `SET_NULL` | Ссылка становится `NULL` | В проекте не используется |

`PROTECT` превращает «мы ничего не удаляем» из обещания в правило, которое соблюдает сама база.

### `related_name`: обратное направление

`ForeignKey` добавляет атрибут и на другой стороне: `project.memberships.all()` возвращает членства проекта. `related_name` задаёт его имя; без него Django назвал бы его `projectmembership_set`.

Если два поля ссылаются на одну модель, их обратные имена должны различаться. У `AuditEvent` есть `actor` и `affected_user`, оба ведут на `User`. Атрибут «все события, где я автор» у пользователя никому не нужен, поэтому у обоих `related_name="+"` — это отключает обратный атрибут.

## `TextChoices`: фиксированный список значений

```python
class Status(models.TextChoices):
    ACTIVE = "active"
    REMOVED = "removed"


status = models.CharField(max_length=10, choices=Status)
```

- В коде пишется `ProjectMembership.Status.ACTIVE`, а не строка `"active"`, поэтому опечатка сразу даёт `AttributeError`, а не тихую ошибку.
- `Status.values` — список хранимых значений; `Status.choices` — пары `(значение, подпись)` для форм. Подпись Django строит из имени: `PROJECT_ADMIN` превращается в «Project Admin».
- `obj.get_status_display()` возвращает подпись.
- `choices` проверяют `full_clean()` и формы, но **не** база. Изменение списка создаёт миграцию, которая ничего не меняет в таблице.

## Ограничения на несколько столбцов

```python
models.UniqueConstraint(fields=["project", "user"], name="unique_project_member")
models.CheckConstraint(
    condition=Q(status="active", removed_at__isnull=True)
    | Q(status="removed", removed_at__isnull=False),
    name="membership_status_matches_removed_at",
)
```

- `UniqueConstraint` с несколькими полями: уникальна каждая **пара**. Боб может состоять во многих проектах, но в каждом — один раз.
- `CheckConstraint` описывает допустимые строки. `Q(...)` — одно условие, `|` означает ИЛИ, запятые внутри `Q` — И. Здесь у активного участника нет времени удаления, а у удалённого оно есть.

### Уникальность с условием

```python
models.UniqueConstraint(
    fields=["project", "user"],
    condition=Q(accepted_at__isnull=True, revoked_at__isnull=True),
    name="one_open_project_invitation",
)
```

С `condition` уникальность действует только для строк, подходящих под условие. PostgreSQL строит **частичный уникальный индекс**: индекс только по этим строкам. У Боба может быть сколько угодно принятых или отозванных приглашений в один проект, но открытое — только одно.

Условие может опираться только на хранимые значения. «Не истекло» зависит от текущего времени, которого индекс не знает, поэтому срок проверяет сервис: перед новым приглашением он отзывает истёкшее открытое, и индекс остаётся верным.

Проверку в Python может обойти ошибка в коде или прямой SQL-запрос; ограничение в базе — нет. Правила про одну строку проект держит в ограничениях, а правила, затрагивающие несколько таблиц, — в сервисах ([Data model](../../../data-model.md#database-constraints)).

### NULL в check-ограничении

`Task` держит `assignee` равным `developer` в статусах разработки. Выражение `F()` ссылается на другой столбец той же строки, поэтому `Q(assignee=F("developer"))` превращается в SQL `assignee_id = developer_id`.

В SQL трёхзначная логика: сравнение с `NULL` не истинно и не ложно, а **неизвестно** (unknown). `NULL = 5` — неизвестно, и `NULL = NULL` — тоже. Ограничение `CHECK` отклоняет строку, только когда условие **ложно**; неизвестное проходит. Поэтому одна такая ветка пропускает задачу `in_progress` без разработчика:

```python
Q(status="in_progress", assignee__isnull=False, assignee=F("developer"))
# assignee=5, developer=NULL: TRUE AND TRUE AND UNKNOWN = UNKNOWN -> принято
```

Исправление — требовать, чтобы обе стороны каждого сравнения были не `NULL`; тогда неизвестное превращается в ложь:

```python
Q(status="in_progress", assignee__isnull=False, developer__isnull=False, assignee=F("developer"))
```

Именно эту дыру нашёл тест для [tasks/models.py](../../../../tasks/models.py): первая версия защищала только `assignee`. Проверяйте ограничения строками, которые должны быть **отклонены**, а не только строками, которые должны пройти.

## `JSONField`

`changes = models.JSONField(default=dict)` хранит словарь как `jsonb` в PostgreSQL. У каждого типа событий аудита свои подробности: название роли, старые и новые значения, список ID. Один JSON-столбец вмещает их все без отдельного столбца на каждое.

Пишите `default=dict`, а не `default={}`: иначе один общий объект `{}` достался бы всем новым строкам.

## Методы и свойства модели

- `@property def is_closed(self)` читается как поле (`project.is_closed`), но вычисляется и не хранится.
- `save()` и `delete()` можно переопределить. `AuditEvent` выбрасывает ошибку в обоих, чтобы события можно было только добавлять. `self._state.adding` равно `True` только до первого сохранения, поэтому новое событие создать можно.
- `obj._meta.label_lower` даёт метку модели, например `projects.project`. `record_event()` сохраняет её как `target_type`.

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/db/models/
- https://docs.djangoproject.com/en/6.1/ref/models/fields/#foreignkey
- https://docs.djangoproject.com/en/6.1/ref/models/constraints/
