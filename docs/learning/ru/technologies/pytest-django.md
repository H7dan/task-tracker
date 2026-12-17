# pytest и pytest-django

**pytest** запускает тесты: функции, чьи имена начинаются с `test_` и которые проверяют результат обычным `assert`. **pytest-django** связывает pytest с Django: загружает настройки и управляет тестовой базой.

## Настройка

[pyproject.toml](../../../../pyproject.toml):

```toml
[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "config.settings"
python_files = ["tests.py", "test_*.py"]
```

- `DJANGO_SETTINGS_MODULE` говорит pytest-django, какие настройки загружать.
- `python_files` указывает, в каких файлах искать тесты. Тесты лежат в пакете `tests/` каждого приложения, например `accounts/tests/test_models.py`.

## Как написать тест

```python
def test_normalize_account_code():
    assert normalize_account_code("abcdefghjk") == "ABCDEFGHJK"
```

Если `assert` не выполняется, pytest показывает оба значения, поэтому специальные методы проверки не нужны.

### Parametrize

```python
@pytest.mark.parametrize("raw", ["ABCDEFGHJK", "abcdefghjk", "  AbcdeFGHJK "])
def test_normalize_account_code(raw):
    assert normalize_account_code(raw) == "ABCDEFGHJK"
```

`parametrize` запускает одну тестовую функцию для каждого значения. Каждый запуск отображается отдельно, поэтому видно, какой именно ввод ломается.

### Ожидание ошибки

```python
with pytest.raises(IntegrityError):
    User.objects.create_user(username="bob", password="x", email_verified_at=timezone.now())
```

Тест проходит, только если код внутри выбросит `IntegrityError`. Это исключение Django выбрасывает, когда база отклоняет строку из-за ограничения.

## База данных в тестах

- По умолчанию тест **не может** обращаться к базе. Так быстрые тесты остаются быстрыми, а работа с базой видна явно.
- `@pytest.mark.django_db` разрешает доступ. Тест выполняется внутри транзакции, которая в конце откатывается, поэтому тесты не видят данные друг друга.
- В начале pytest-django создаёт отдельную базу `test_task_tracker` и применяет все миграции; в конце она удаляется. Ваши данные для разработки не затрагиваются.
- PostgreSQL должен быть запущен. Если Docker остановлен, тесты, которым нужна база, не смогут подключиться. Когда тесты зависают или падают с ошибками подключения, первым делом проверьте `docker compose ps`.

## Фикстуры

**Фикстура** (fixture) — значение, которое pytest готовит для теста: напишите её имя как параметр теста, и pytest его передаст. Фикстуры, которые уже используются:

| Фикстура | Что даёт |
|---|---|
| `client` | Поддельный браузер: `client.get(url)`, `client.post(url, data)`; `client.force_login(user)` входит без пароля |
| `monkeypatch` | Временно подменяет атрибут, например `monkeypatch.setattr(services, "generate_account_code", fake)`; после теста всё восстанавливается |
| `mailoutbox` | Отправленные письма (см. [Отправка писем](django-email.md#письма-в-тестах)) |
| `django_capture_on_commit_callbacks` | Запускает функции `transaction.on_commit` в тестах (та же заметка) |

`pytestmark = pytest.mark.django_db` в начале файла применяет маркер ко всем тестам в нём.

### Свои фикстуры в `conftest.py`

Фикстуры из файла `conftest.py` доступны всем тестам в его папке и ниже, без импорта. В корневом [conftest.py](../../../../conftest.py) лежат те, что нужны нескольким приложениям.

Это **фикстуры-фабрики**: фикстура возвращает функцию, поэтому один тест может создать сколько угодно объектов, каждый со своими аргументами:

```python
@pytest.fixture
def make_user(db):
    def make(username="alice", **fields):
        return User.objects.create_user(username=username, password=PASSWORD, **fields)

    return make


def test_example(make_user):
    alice, bob = make_user("alice"), make_user("bob")
```

Фикстура может использовать другие фикстуры: `make_project` берёт `make_user`, а фикстура `db` даёт доступ к базе, как маркер `django_db`.

`make_project` создаёт проекты через настоящий сервис `create_project()`, поэтому тестовые данные всегда похожи на реальные: владелец с членством и ролями. `add_member` пишет членство напрямую: настоящий способ вступить в проект — приглашение и его принятие — требует двух вызовов сервисов и проверяется своими тестами.

### Быстрые тесты: `settings` и хешер паролей

Фикстура `settings` из pytest-django меняет настройку Django на время одного теста и потом восстанавливает её. Корневой `conftest.py` использует её в **autouse**-фикстуре, которая выполняется для каждого теста без упоминания:

```python
@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
```

Django хеширует пароли алгоритмом PBKDF2, который специально медленный, чтобы украденные хеши было трудно подобрать. Тесты создают сотни пользователей, и эта защита им не нужна; с MD5 весь набор работает в несколько раз быстрее. Рабочие настройки не затрагиваются.

## Что тестировать

Приоритеты тестирования проекта описаны в [Architecture](../../../architecture.md#testing-priorities). Коротко: тестируйте правила, нарушение которых приведёт к утечке данных или их порче; тривиальные тесты вроде «поле существует» не нужны.

Для бага: сначала напишите тест, который его воспроизводит и падает, затем исправляйте код, пока тест не пройдёт. После этого тест защищает от возвращения бага.

## Покрытие тестами

**Покрытие** (coverage) — доля строк кода, которые хотя бы раз выполнились во время тестов. Их записывает пакет `coverage`; плагин `pytest-cov` запускает его из pytest с флагом `--cov`. Настройки лежат в `pyproject.toml`:

```toml
[tool.coverage.run]
source = ["accounts", "audit", "comments", "config", "projects", "tasks"]
omit = ["*/tests/*", "*/test_*.py", "*/migrations/*", "conftest.py"]
branch = true
```

- `source` перечисляет код, который измеряется; тесты и миграции исключены, потому что они только завышали бы цифру.
- `branch = true` дополнительно проверяет, что выполнились обе ветки каждого `if`. В отчёте `51->exit` значит, что переход со строки 51 в конец функции ни разу не случился.

Отчёт показывает каждый файл с номерами строк, до которых не дошёл ни один тест (`Missing`). Читай его как список мест, куда стоит посмотреть, а не как оценку: строка может выполниться в тесте, который её результат не проверяет, а некоторые строки недостижимы намеренно, например ветка для гонки, которую уже исключает блокировка. Минимального процента в проекте нет, чтобы никто не писал бесполезный тест ради цифры.

## Команды

```powershell
.\.venv\Scripts\pytest                          # все тесты
.\.venv\Scripts\pytest -v                       # с именами тестов
.\.venv\Scripts\pytest accounts                 # одно приложение
.\.venv\Scripts\pytest -k normalize             # тесты, в имени которых есть "normalize"
.\.venv\Scripts\pytest -x                       # остановиться на первой ошибке
.\.venv\Scripts\pytest --reuse-db               # не пересоздавать тестовую базу между запусками (быстрее)
.\.venv\Scripts\pytest --cov                    # с отчётом о покрытии
```

## Что почитать

- https://docs.pytest.org/en/stable/getting-started.html
- https://pytest-django.readthedocs.io/en/latest/
