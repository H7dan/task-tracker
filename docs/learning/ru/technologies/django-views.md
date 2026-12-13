# Представления

**Представление** (view) — это функция Python (или класс), которая получает HTTP-запрос и возвращает HTTP-ответ. В этом проекте представления только переводят HTTP в вызовы сервисов и обратно; бизнес-правила живут в сервисах (см. [Architecture](../../../architecture.md#layers)).

## От URL до ответа

1. Браузер запрашивает `/accounts/profile/`.
2. Django проходит по `urlpatterns` в [config/urls.py](../../../../config/urls.py). `path("accounts/", include("accounts.urls"))` отрезает `accounts/` и продолжает поиск в [accounts/urls.py](../../../../accounts/urls.py).
3. Совпадает `path("profile/", views.profile, name="profile")`, и Django вызывает `views.profile(request)`.
4. Представление возвращает `HttpResponse`: обычно `render(...)` (HTML из шаблона) или `redirect(...)` (статус 302 с новым адресом).

Части пути можно захватывать: `path("verify-email/<str:token>/", views.verify_email)` вызывает `verify_email(request, token="...")`.

## Имена URL

`name="profile"` даёт маршруту имя. Код и шаблоны ссылаются на имя, а не на путь: `redirect("profile")`, `reverse("profile")`, `{% url 'profile' %}`. Если путь изменится, правится только `urls.py`.

У URL аккаунтов нет `app_name` (пространства имён). Встроенные представления аутентификации Django ищут имена вроде `password_reset_done` без пространства имён, и с ним они бы сломались.

## Функции-представления

[accounts/views.py](../../../../accounts/views.py):

```python
@login_required
@require_POST
def profile_email(request):
    email_form = EmailForm(request.POST)
    if email_form.is_valid():
        try:
            services.set_email(actor=request.user, email=email_form.cleaned_data["email"])
        except ValidationError as e:
            email_form.add_error("email", e)
        else:
            messages.success(request, "Email saved.")
            return redirect("profile")
    return _render_profile(request, email_form=email_form)
```

- `request.user` — вошедший пользователь (или `AnonymousUser`); его подставляет middleware аутентификации.
- `request.POST` содержит отправленные поля формы.
- Представление проверяет форму, вызывает сервис и превращает `ValidationError` из сервиса в ошибку формы. Оно ничего не знает о нижнем регистре email или подтверждении.

## Декораторы

Декоратор оборачивает функцию и добавляет поведение перед её запуском.

| Декоратор | Действие |
|---|---|
| `@login_required` | Анонимного пользователя перенаправляет на `LOGIN_URL` с `?next=<текущий путь>` |
| `@require_POST` | Любой метод, кроме POST, получает 405 Method Not Allowed |
| `@require_http_methods(["GET", "POST"])` | Разрешены только перечисленные методы |

Порядок важен: декораторы применяются снизу вверх, поэтому верхний `@login_required` срабатывает первым.

## Post/Redirect/Get

После успешного POST представление возвращает `redirect(...)`, а не рисует страницу. Браузер затем загружает страницу через GET. Без перенаправления обновление страницы отправило бы форму повторно, например сменило бы email дважды. При ошибке в форме представление рисует страницу сразу, чтобы пользователь увидел ошибки и введённые значения.

## GET не должен менять данные

`verify_email` на GET показывает только кнопку Confirm, а подтверждает на POST. Почтовые сканеры и превью ссылок открывают ссылки автоматически через GET; если бы GET подтверждал email, сканер мог бы подтвердить адрес, который владелец не подтверждал. По тому же правилу выход возможен только через POST.

## Сообщения

`messages.success(request, "Email saved.")` сохраняет одноразовое сообщение в сессии. Следующая отрисованная страница показывает его (цикл в [templates/base.html](../../../../templates/base.html)), после чего оно исчезает. Так сообщение переживает перенаправление.

## 404 и 403

Два исключения превращаются в страницы ошибок без кода в представлении:

- `Http404`, обычно из `get_object_or_404(queryset, pk=...)`, даёт **404 Not Found**.
- `django.core.exceptions.PermissionDenied`, которое выбрасывает сервис или помощник вроде `require_permission()`, даёт **403 Forbidden**.

Проект использует их для разных ситуаций ([projects/views.py](../../../../projects/views.py)):

- Пользователь, который не состоит в проекте, получает 404: для него проекта не существует, и его ID ничего не раскрывает.
- Участник без нужного права получает 403: проект он и так знает, прятать его бессмысленно.

Транзакция вокруг вызова всё равно откатывается: исключение проходит через `transaction.atomic()` раньше, чем Django превратит его в ответ.

## Встроенные представления-классы

Django поставляет представления для входа, выхода, смены и сброса пароля. Это классы; `as_view()` превращает класс в функцию-представление, а его аргументы заменяют атрибуты класса:

```python
auth_views.LoginView.as_view(template_name="accounts/form.html", extra_context={"title": "Log in"})
```

Что делает каждое из них, см. в [Аутентификации](django-auth.md).

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/http/urls/
- https://docs.djangoproject.com/en/6.1/topics/http/views/
- https://docs.djangoproject.com/en/6.1/ref/contrib/messages/
