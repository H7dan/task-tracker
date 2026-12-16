# Шаблоны

**Шаблон** — это HTML-файл с местами для подстановки. `render(request, "accounts/profile.html", context)` заполняет его значениями из `context` и возвращает HTML.

## Синтаксис

| Синтаксис | Значение |
|---|---|
| `{{ user.email }}` | Вставить значение |
| `{% if %}…{% endif %}`, `{% for %}…{% endfor %}` | Теги логики |
| `{% url 'profile' %}` | Путь именованного URL |
| `{% csrf_token %}` | Скрытое поле CSRF, обязательно в каждой POST-форме |
| `{{ title\|default:"Task Manager" }}` | Фильтр меняет значение |

`user`, `request` и `messages` доступны в каждом шаблоне благодаря context processors в настройке `TEMPLATES`.

## Наследование

[templates/base.html](../../../../templates/base.html) содержит каркас страницы: навигацию, баннер о подтверждении email и сообщения. В нём объявлен `{% block content %}{% endblock %}`. Шаблон страницы начинается с `{% extends "base.html" %}` и заполняет только этот блок. Баннер написан один раз и появляется на каждой странице.

## Где Django ищет шаблоны

```python
"DIRS": [BASE_DIR / "templates"],
"APP_DIRS": True,
```

1. Сначала `DIRS`: общие для проекта шаблоны вроде `base.html`.
2. Затем папка `templates/` каждого приложения в порядке `INSTALLED_APPS`.

Побеждает первый найденный файл с запрошенным именем. У Django Admin тоже есть шаблоны `registration/login.html`, `registration/password_reset_form.html` и другие. Если бы наши шаблоны назывались так же, приложение, стоящее раньше, подменило бы страницу другого. Поэтому шаблоны аккаунтов лежат в `accounts/` (например, `accounts/templates/accounts/form.html`), и каждое представление явно называет свой шаблон.

## Один шаблон для многих форм

[accounts/form.html](../../../../accounts/templates/accounts/form.html) выводит заголовок, `{{ form.as_div }}` и кнопку отправки. Его используют регистрация, вход, сброс и смена пароля; встроенные представления паролей уже кладут `title` в контекст, остальные передают его через `extra_context`. Простые страницы, которые только показывают текст, используют `accounts/message.html`.

## Подключение части шаблона

`{% include "tasks/_assignee.html" %}` вставляет другой шаблон с текущим контекстом. И список задач, и страница задачи показывают «кто действует следующим или в каком пуле задача», поэтому эта логика живёт в одном маленьком файле. Ведущий `_` отмечает шаблон, который никогда не отображается сам по себе.

## Автоэкранирование

Django по умолчанию экранирует значения: `<script>` в имени пользователя выводится как `&lt;script&gt;`, так что ввод пользователя не может внедрить HTML или JavaScript (атака XSS). Текстовые письма — не HTML, поэтому их шаблоны используют `{% autoescape off %}`; иначе `&` в имени пришёл бы как `&amp;`.

## CSRF

CSRF (cross-site request forgery, подделка межсайтового запроса) — атака, при которой чужой сайт заставляет браузер пользователя отправить форму на наш сайт, пока пользователь вошёл в систему. `CsrfViewMiddleware` отклоняет POST-запросы без правильного токена, а `{% csrf_token %}` добавляет этот токен в наши собственные формы.

## Значения для JavaScript

Страница регистрации проверяет пароль в браузере, и ей нужна минимальная длина из `AUTH_PASSWORD_VALIDATORS`. [accounts/templates/accounts/register.html](../../../../accounts/templates/accounts/register.html) передаёт её фильтром `json_script`:

```django
{{ min_password_length|json_script:"min-password-length" }}
```

На выходе получается `<script id="min-password-length" type="application/json">8</script>`. Скрипт читает значение так: `JSON.parse(document.getElementById("min-password-length").textContent)`. Можно было бы написать `const minLength = {{ min_password_length }};` прямо в JavaScript — для числа это сработает, но для текста небезопасно: автоэкранирование защищает HTML, а не JavaScript, поэтому значение с `</script>` или кавычками могло бы вырваться из скрипта. `json_script` экранирует значение именно для этого места.

Страницы добавляют свои скрипты через `{% block scripts %}` в конце [templates/base.html](../../../../templates/base.html), когда форма уже есть на странице.

Проверка в браузере даёт мгновенную подсказку, но JavaScript можно отключить или отправить запрос без страницы, поэтому сервер всегда повторяет проверки.

## Собственные шаблонные теги

Шаблон не может вызвать Python-функцию с аргументами, поэтому повторяющаяся логика отображения выносится в **шаблонный тег**. Тег живёт в `<app>/templatetags/<library>.py` (в папке нужен `__init__.py`), а шаблон загружает библиотеку по имени файла:

```python
# projects/templatetags/members.py
register = template.Library()


@register.simple_tag(takes_context=True)
def member(context, user):
    return member_link(context["members"], user)
```

```django
{% load members %}
{% member task.assignee %}
```

`takes_context=True` передаёт контекст шаблона первым аргументом, поэтому тег может прочитать `members`, который туда положило представление. `{% load %}` действует в пределах файла: подключаемый шаблон, например `_assignee.html`, загружает библиотеку сам.

## Безопасный HTML из Python: format_html

Автоэкранирование защищает значения, выведенные через `{{ }}`. Python-функция, которая возвращает HTML, должна экранировать значения сама. `format_html()` работает как `str.format()`, но экранирует каждый аргумент и помечает результат как безопасный, поэтому шаблон выводит его без повторного экранирования:

```python
format_html('<a href="{}">{}</a>', url, membership.label)
```

Имя вида `<script>` превращается в `&lt;script&gt;`. Никогда не собирайте HTML через f-строки и `mark_safe()`: одно забытое экранирование — и дыра для XSS. `format_html_join(separator, format, rows)` делает то же для списка.

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/templates/
- https://docs.djangoproject.com/en/6.1/ref/templates/builtins/
- https://docs.djangoproject.com/en/6.1/howto/csrf/
