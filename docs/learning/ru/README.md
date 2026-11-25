# Учебные заметки

Перевод [английского оригинала](../en/README.md). При расхождении верна английская версия.

Заметки объясняют, что уже сделано и как работают используемые технологии. Они нужны, чтобы изучать код, а не чтобы искать правила: бизнес-правила живут в документах из [Documentation guide](../../documentation-guide.md).

## Как читать

1. Читайте заметки шагов по порядку. Каждая рассказывает, что сделано, и ссылается на технологии.
2. Открывайте заметку о технологии, когда шаг впервые на неё ссылается.
3. Выполните команды из раздела «Проверьте сами» и ответьте на вопросы для самопроверки, прежде чем идти дальше.

## Шаги

| Шаг | Заметка |
|---|---|
| 1.1 | [Каркас проекта](steps/1.1-project-skeleton.md) |

## Технологии

Кратко (основы считаются известными):

- [venv и pip](technologies/venv-and-pip.md) — изолированные пакеты Python
- [Docker Compose](technologies/docker-compose.md) — локальный контейнер PostgreSQL
- [PostgreSQL](technologies/postgresql.md) — почему эта база и как Django к ней подключается

Подробно:

- [Структура Django-проекта](technologies/django-project.md) — проект, приложения, настройки, URL, `manage.py`
- [Настройки из переменных окружения](technologies/env-settings.md) — `.env` и `python-dotenv`
- [Своя модель пользователя](technologies/custom-user-model.md) — `AbstractUser`, ограничения, Django Admin
- [Миграции](technologies/migrations.md) — как изменения моделей попадают в базу
- [pytest и pytest-django](technologies/pytest-django.md) — тесты и тестовая база
- [Ruff](technologies/ruff.md) — линтер и форматтер
