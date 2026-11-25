# PostgreSQL

PostgreSQL хранит все данные приложения. Он работает в Docker (см. [Docker Compose](docker-compose.md)).

## Почему PostgreSQL

Проект опирается на возможности, которых SQLite полноценно не даёт:

- блокировка строк через `SELECT ... FOR UPDATE` для одновременного взятия задач и смены статусов ([Architecture](../../../architecture.md#transactions-and-locking));
- условные ограничения, например «только одно открытое приглашение на проект и пользователя»;
- надёжная работа при множестве одновременных подключений.

## Как подключается Django

- `DATABASES` в [config/settings.py](../../../../config/settings.py) использует движок `django.db.backends.postgresql`. Параметры подключения берутся из переменных окружения.
- Движок общается с PostgreSQL через драйвер **psycopg 3** (пакет `psycopg`). Код Django не использует его напрямую: ORM переводит запросы в SQL.
- В тестах pytest-django создаёт отдельную базу `test_<имя>` и удаляет её после (см. [pytest-django](pytest-django.md)).

## Заглянуть внутрь

```powershell
docker compose exec db psql -U task_tracker -d task_tracker
```

Полезные команды `psql`: `\dt` — список таблиц, `\d accounts_user` — таблица пользователей с ограничениями и индексами, `\q` — выход.
