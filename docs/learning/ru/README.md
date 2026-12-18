# Учебные заметки

Перевод [английского оригинала](../en/README.md). При расхождении верна английская версия.

Заметки объясняют, что уже сделано и как работают используемые технологии. Они нужны, чтобы изучать код, а не чтобы искать правила: бизнес-правила живут в документах из [Documentation guide](../../documentation-guide.md).

## Как читать

1. Читайте заметки шагов по порядку. Каждая рассказывает, что сделано, и ссылается на технологии.
2. Открывайте заметку о технологии, когда шаг впервые на неё ссылается.
3. В заметках до шага 1.11 есть ещё команды «Проверьте сами» и вопросы для самопроверки; заметки начиная с фазы 2 короткие, и этих разделов в них нет.

## Шаги

| Шаг | Заметка |
|---|---|
| 1.1 | [Каркас проекта](steps/1.1-project-skeleton.md) |
| 1.2 | [Аккаунты](steps/1.2-accounts.md) |
| 1.3 | [Проекты, членство и роли](steps/1.3-projects-and-roles.md) |
| 1.4 | [Приглашения](steps/1.4-invitations.md) |
| 1.5 | [Задачи](steps/1.5-tasks.md) |
| 1.6 | [Жизненный цикл задачи](steps/1.6-task-lifecycle.md) |
| 1.7 | [Удаление участников и владение проектом](steps/1.7-member-removal-and-ownership.md) |
| 1.8 | [Список задач и журнал аудита](steps/1.8-task-list-and-audit-log.md) |
| 1.9 | [Имена участников](steps/1.9-member-names.md) |
| 1.10 | [Внешний вид](steps/1.10-visual-design.md) |
| 1.11 | [Приёмка Phase 1](steps/1.11-phase-1-acceptance.md) |
| 2.1 | [Файловое хранилище](steps/2.1-file-storage.md) |
| 2.2 | [Комментарии](steps/2.2-comments.md) |
| 2.3 | [Файлы в комментариях](steps/2.3-comment-attachments.md) |
| 2.4 | [Файлы задачи и их удаление](steps/2.4-task-attachments.md) |
| 2.5 | [Компактная страница задачи](steps/2.5-compact-task-page.md) |
| 2.6 | [Приёмка Фазы 2](steps/2.6-phase-2-acceptance.md) |
| 3.1 | [Контракт ошибок](steps/3.1-error-contract.md) |
| 3.2 | [Единообразие интерфейса](steps/3.2-interface-consistency.md) |
| 3.3 | [Повторяющаяся логика](steps/3.3-repeated-logic.md) |
| 3.4 | [Контракт запросов](steps/3.4-request-contract.md) |
| 3.5 | [Проверка данных](steps/3.5-data-review.md) |
| 3.6 | [Приёмка Phase 3](steps/3.6-phase-3-acceptance.md) |
| 4.1 | [Outbox для писем](steps/4.1-email-outbox.md) |
| 4.2 | [Настройки писем и письма о задачах](steps/4.2-email-preferences.md) |
| 4.3 | [Подписка на комментарии задачи](steps/4.3-comment-following.md) |
| 4.4 | [Приёмка Phase 4](steps/4.4-phase-4-acceptance.md) |
| 5.1 | [Docker-образ и сервис app](steps/5.1-docker-image.md) |
| 5.2 | [Приёмка Phase 5](steps/5.2-phase-5-acceptance.md) |

## Технологии

Кратко (основы считаются известными):

- [venv и pip](technologies/venv-and-pip.md) — изолированные пакеты Python
- [Docker Compose](technologies/docker-compose.md) — локальные контейнеры PostgreSQL, RustFS и Mailpit, одноразовые контейнеры
- [Docker-образ](technologies/docker-image.md) — Dockerfile и слои, `.dockerignore`, команда запуска, `exec` и сигналы остановки, Gunicorn, WhiteNoise, профили Compose
- [PostgreSQL](technologies/postgresql.md) — почему эта база и как Django к ней подключается

Подробно:

- [Структура Django-проекта](technologies/django-project.md) — проект, приложения, настройки, URL, `manage.py`
- [Настройки из переменных окружения](technologies/env-settings.md) — `.env` и `python-dotenv`
- [Своя модель пользователя](technologies/custom-user-model.md) — `AbstractUser`, ограничения, Django Admin
- [Миграции](technologies/migrations.md) — как изменения моделей попадают в базу, миграции данных через `RunPython`
- [pytest и pytest-django](technologies/pytest-django.md) — тесты, тестовая база, фикстуры, быстрый хешер паролей, покрытие тестами
- [Ruff](technologies/ruff.md) — линтер и форматтер
- [Представления](technologies/django-views.md) — URL, представления, декораторы, Post/Redirect/Get, сообщения и context processor, 404 и 403, свои страницы ошибок, своё middleware с `process_exception` и заголовок `Referer`, страница, которая падает после возврата, объявленные HTTP-методы у встроенных представлений, проверка всех URL в тесте
- [Шаблоны](technologies/django-templates.md) — наследование, поиск шаблонов, подключение частей, автоэкранирование, CSRF, значения для JavaScript, собственные шаблонные теги, `format_html`, дополнение блока через `block.super`, даты в одном формате, `pluralize`
- [Статические файлы и тема](technologies/static-files-and-css.md) — `STATICFILES_DIRS`, CSS-переменные, светлая и тёмная тема с переключателем, 60/30/10, контраст, модальные окна, диалог без скрипта, загрузка страницы в диалог через `fetch`, метки статуса и `text-box`, медиазапросы для узких экранов, отсчёт перед подтверждением, две колонки на grid, `<details>`, визуально скрытые элементы и специфичность, растущее текстовое поле, загрузка скриптов с `defer`, никаких встроенных скриптов ради Content-Security-Policy
- [Формы](technologies/django-forms.md) — проверка ввода, ошибки сервисов в формах, поля, зависящие от данных, подписи вариантов из модели, две формы на одной странице
- [Аутентификация](technologies/django-auth.md) — хеширование паролей, сессии, встроенные представления, ссылки сброса
- [Подписанные токены](technologies/django-signing.md) — `django.core.signing` для подтверждения email
- [Отправка писем](technologies/django-email.md) — HTML и текстовая версии, один шаблон с inline-стилями, `MAILERS` и SMTP, почтовая ловушка Mailpit, outbox с `transaction.on_commit` и повторами, `skip_locked`, команды manage.py, письма в тестах
- [Транзакции и блокировки строк](technologies/django-transactions.md) — `atomic`, savepoint, `IntegrityError`, `select_for_update` и `of`, намеренная блокировка присоединённой строки, порядок блокировок, строка, которую запрос пока не находит, одна блокировка на весь проект и почему не сервис блокировок, тест гонки
- [Модели и связи](technologies/django-models.md) — `ForeignKey`, `on_delete`, `TextChoices`, ограничения на несколько столбцов и с условием, NULL в check-ограничениях, `JSONField`
- [QuerySet](technologies/django-querysets.md) — ленивые запросы, фильтрация через связи, N+1 и проверка целой страницы, сортировка через `Case` и `nulls_last`, `Subquery` и `OuterRef`, `Prefetch` со срезом, свои QuerySet, `get_or_create`
- [Пагинация](technologies/django-pagination.md) — `Paginator`, `get_page`, устойчивый порядок, ссылки на страницы через `querystring`
- [Хранилище браузера](technologies/browser-storage.md) — `localStorage`, `sessionStorage` и cookies, почему сервер им не доверяет, `location.replace`, черновик комментария и его удаление при входе, одноразовые сообщения в сессии, ключи, общие с Django Admin
- [Объектное хранилище](technologies/object-storage.md) — S3, бакеты и ключи, presigned URL и подписанный адрес, `django-storages` и `boto3`, `InMemoryStorage` в тестах
- [Логирование](technologies/logging.md) — логгеры, уровни, обработчики и фильтры, логгеры Django, логи в консоль для Docker, никаких секретов в логах, включая строки запросов `runserver`, фильтр, который не выбрасывает исключений, тесты логов
- [Загрузка файлов](technologies/file-uploads.md) — `multipart/form-data`, `request.FILES`, несколько файлов в одном поле, магические байты и контейнеры, макросы в офисных файлах, скрытое поле выбора файлов со списком, собранным через `DataTransfer`
