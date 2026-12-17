# Templates

A **template** is an HTML file with placeholders. `render(request, "accounts/profile.html", context)` fills it with values from `context` and returns the HTML.

## Syntax

| Syntax | Meaning |
|---|---|
| `{{ user.email }}` | Insert a value |
| `{% if %}…{% endif %}`, `{% for %}…{% endfor %}` | Logic tags |
| `{% url 'profile' %}` | Path of a named URL |
| `{% csrf_token %}` | Hidden CSRF field, required in every POST form |
| `{{ title\|default:"Task Manager" }}` | A filter changes a value |

`user`, `request`, and `messages` are available in every template thanks to the context processors in `TEMPLATES` settings.

## Inheritance

[templates/base.html](../../../../templates/base.html) holds the page skeleton: navigation, the verified-email banner, and messages. It declares `{% block content %}{% endblock %}`. A page template starts with `{% extends "base.html" %}` and fills only that block. The banner is written once and appears on every page.

## Where Django looks for templates

```python
"DIRS": [BASE_DIR / "templates"],
"APP_DIRS": True,
```

1. `DIRS` first: project-wide templates such as `base.html`.
2. Then each app's `templates/` folder, in `INSTALLED_APPS` order.

The first file found with the requested name wins. Django Admin also has templates named `registration/login.html`, `registration/password_reset_form.html`, and others. If our templates used the same names, whichever app comes first would replace the other's page. So account templates live under `accounts/` (for example `accounts/templates/accounts/login.html`) and every view names its template explicitly.

## One template for many forms

[templates/form.html](../../../../templates/form.html) renders an optional link back, the title, `{{ form.as_div }}`, and a submit button. Password reset and change, project creation, and the assign and tester pages use it; the built-in password views already put a `title` into the context, and the others pass it with `extra_context` or from the view. A view adds `back_url` and `back_label` for the link back, and `project` and `task` add their names to the browser tab title. Simple pages that only show text use `accounts/message.html`.

A page that needs a little more extends it and overrides one block. `{{ block.super }}` inserts the parent's content of that block, so the child adds to it instead of copying it:

```django
{% extends "form.html" %}
{% block form %}
  {{ block.super }}
  <p><a href="{% url 'password_reset' %}">Forgot your password?</a></p>
{% endblock %}
```

This is [accounts/login.html](../../../../accounts/templates/accounts/login.html). The generic page knows nothing about login: each special case lives in its own small template, not in an `{% if %}` branch of the shared one.

## Including a piece of a template

`{% include "tasks/_assignee.html" %}` inserts another template with the current context. The task list and the task page both show "who acts next, or the pool", so that logic lives in one small file. The leading `_` marks a template that is never rendered on its own.

## Autoescaping

Django escapes values by default: `<script>` in a username is output as `&lt;script&gt;`, so user input cannot inject HTML or JavaScript (an XSS attack). Plain-text emails are not HTML, so their templates use `{% autoescape off %}`; otherwise `&` in a name would arrive as `&amp;`.

## CSRF

CSRF (cross-site request forgery) is an attack where another site makes the user's browser submit a form to our site while the user is signed in. `CsrfViewMiddleware` rejects POST requests without a valid token, and `{% csrf_token %}` adds that token to our own forms.

## Values for JavaScript

The registration page checks the password in the browser and needs the minimum length from `AUTH_PASSWORD_VALIDATORS`. [accounts/templates/accounts/register.html](../../../../accounts/templates/accounts/register.html) passes it with the `json_script` filter:

```django
{{ min_password_length|json_script:"min-password-length" }}
```

This outputs `<script id="min-password-length" type="application/json">8</script>`. The script reads it with `JSON.parse(document.getElementById("min-password-length").textContent)`. Writing `const minLength = {{ min_password_length }};` straight into JavaScript would also work for a number, but for text it is unsafe: autoescaping protects HTML, not JavaScript, so a value containing `</script>` or quotes could break out of the script. `json_script` escapes the value for this place.

Pages add their own scripts through `{% block scripts %}` in the `<head>` of [templates/base.html](../../../../templates/base.html), with `defer`, so they run after the form exists in the page ([Loading scripts](static-files-and-css.md#loading-scripts)). `json_script` outputs data, not code, so a Content-Security-Policy that forbids inline scripts does not block it.

A browser check gives instant feedback, but anyone can switch JavaScript off or send a request without the page, so the server always repeats the checks.

## Custom template tags

A template cannot call a Python function with arguments, so repeated display logic goes into a **template tag**. A tag lives in `<app>/templatetags/<library>.py` (the folder needs an `__init__.py`), and a template loads the library by file name:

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

`takes_context=True` passes the template context as the first argument, so the tag can read `members`, which the view put there. `{% load %}` works per file: an included template such as `_assignee.html` loads the library itself.

## Safe HTML from Python: format_html

Autoescaping protects values printed with `{{ }}`. A Python function that returns HTML must escape values itself. `format_html()` works like `str.format()`, but escapes every argument and marks the result as safe, so the template prints it without escaping it again:

```python
format_html('<a href="{}">{}</a>', url, membership.label)
```

A name like `<script>` becomes `&lt;script&gt;`. Never build HTML with f-strings and `mark_safe()`: one forgotten escape is an XSS hole. `format_html_join(separator, format, rows)` does the same for a list.

## Dates in one format

`{{ task.created_at|date:"Y-m-d H:i" }}` works, but the format written in every template is repeated many times. Django has named formats instead: `{{ value|date }}` uses `DATE_FORMAT`, and `{{ value|date:"DATETIME_FORMAT" }}` uses `DATETIME_FORMAT`.

Setting `DATE_FORMAT` in `settings.py` is not enough: localization is always on since Django 5.0, and the format of the current language (`en`) wins over the setting. A **format module** overrides the language's formats:

```python
# config/settings.py
FORMAT_MODULE_PATH = "config.formats"

# config/formats/en/formats.py
DATE_FORMAT = "Y-m-d"
DATETIME_FORMAT = "Y-m-d H:i"
```

Django looks for `config/formats/<language>/formats.py` and takes the names it defines from there, the rest from its own `en` formats. Django Admin uses the same formats. See [config/formats/en/formats.py](../../../../config/formats/en/formats.py).

## Plural endings: `pluralize`

`{{ count }} file{{ count|pluralize }}` adds `s` unless the count is 1: "1 file", "3 files". Other endings are given as an argument, such as `{{ count|pluralize:"y,ies" }}`. It fits English only; a translated site uses `ngettext` instead. See [comments/templates/comments/emails/comment.txt](../../../../comments/templates/comments/emails/comment.txt).

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/i18n/formatting/#creating-custom-format-files
- https://docs.djangoproject.com/en/6.1/topics/templates/
- https://docs.djangoproject.com/en/6.1/ref/templates/builtins/
- https://docs.djangoproject.com/en/6.1/howto/csrf/
