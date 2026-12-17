# Views

A **view** is a Python function (or class) that receives an HTTP request and returns an HTTP response. In this project views only translate HTTP into service calls and back; business rules live in services (see [Architecture](../../../architecture.md#layers)).

## From URL to response

1. The browser requests `/accounts/profile/`.
2. Django walks `urlpatterns` in [config/urls.py](../../../../config/urls.py). `path("accounts/", include("accounts.urls"))` cuts off `accounts/` and continues in [accounts/urls.py](../../../../accounts/urls.py).
3. `path("profile/", views.profile, name="profile")` matches, so Django calls `views.profile(request)`.
4. The view returns an `HttpResponse`: usually `render(...)` (HTML from a template) or `redirect(...)` (status 302 with a new address).

Parts of a path can be captured: `path("verify-email/<str:token>/", views.verify_email)` calls `verify_email(request, token="...")`.

## URL names

`name="profile"` gives a route a name. Code and templates refer to the name instead of the path: `redirect("profile")`, `reverse("profile")`, `{% url 'profile' %}`. If the path changes, only `urls.py` changes.

The account URLs have no `app_name` (namespace). Django's built-in auth views look up names such as `password_reset_done` without a namespace, so adding one would break them.

## Function views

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
            show_error(request, e, email_form)
        else:
            messages.success(request, "Email saved.")
            return redirect("profile")
    return _render_profile(request, email_form=email_form)
```

- `request.user` is the signed-in user (or `AnonymousUser`), set by the authentication middleware.
- `request.POST` holds the submitted form fields.
- The view checks the form, calls the service, and passes a service `ValidationError` to `show_error()` ([config/errors.py](../../../../config/errors.py)), which opens it in the error dialog. It knows nothing about lowercase emails or verification.

## Decorators

A decorator wraps a function and adds behavior before it runs.

| Decorator | Effect |
|---|---|
| `@login_required` | Anonymous users are redirected to `LOGIN_URL` with `?next=<current path>` |
| `@require_GET` | Any method other than GET gets 405 Method Not Allowed, HEAD included |
| `@require_POST` | Any method other than POST gets 405 Method Not Allowed |
| `@require_http_methods(["GET", "POST"])` | Only the listed methods are allowed |

Order matters: decorators apply bottom-up, so `@login_required` on top runs first.

A view without a method decorator accepts every method: a `PUT` or `DELETE` runs the same code as GET. So every view of this project declares its methods ([Request handling](../../../architecture.md#request-handling)).

## Post/Redirect/Get

After a successful POST the view returns `redirect(...)` instead of rendering a page. The browser then loads the page with GET. Without the redirect, refreshing the page would resend the form, for example changing the email twice. On a form error the view renders the page directly, so the user sees the errors and the typed values.

## GET must not change data

`verify_email` shows only a Confirm button on GET and verifies on POST. Mail scanners and link previews open links automatically with GET; if GET verified the email, a scanner could confirm an address its owner never confirmed. The same rule makes logout POST-only.

## Messages

`messages.success(request, "Email saved.")` stores a one-time message in the session. The next rendered page shows it (the loop in [templates/base.html](../../../../templates/base.html)) and then it disappears. This is how a message survives the redirect.

A message has a level: `success`, `error`, and others. The project shows them in two ways: success as a banner at the top, errors in a dialog over the page. The split is made by a **context processor**, a function listed in `TEMPLATES["OPTIONS"]["context_processors"]` that Django calls for every page rendered with `render(request, ...)`; the dictionary it returns is added to the template variables. `split_messages()` in [config/errors.py](../../../../config/errors.py) returns `banner_messages` and `error_messages`, so `base.html` needs no level checks.

## 404 and 403

Two exceptions turn into error pages without any code in the view:

- `Http404`, usually raised by `get_object_or_404(queryset, pk=...)`, returns **404 Not Found**.
- `django.core.exceptions.PermissionDenied`, raised by a service or a helper such as `require_permission()`, returns **403 Forbidden**.

The project uses them for different situations ([projects/views.py](../../../../projects/views.py)):

- A user who is not a member of a project gets 404: for them the project does not exist, and its ID reveals nothing.
- A member who lacks a permission gets 403: they already know the project, so hiding it makes no sense.

A transaction around the call is still rolled back, because the exception passes through `transaction.atomic()` before Django turns it into a response.

These pages are right when a page is opened (GET). After a form or a button (POST), the project returns to the page with the error in a dialog instead; see [own middleware](#own-middleware).

## Own middleware

Middleware is a layer around every request ([Django project structure](django-project.md#middleware)). A middleware class gets `get_response`, the next layer, and is called with each request:

```python
class PostErrorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Code here runs before the view, for example reading the session.
        return self.get_response(request)

    def process_exception(self, request, exception): ...
```

`process_exception()` is an optional hook: Django calls it when the view raises an exception. When it returns a response, Django sends that response; when it returns `None`, Django goes on as before and renders the 403, 404, or 500 page. [config/errors.py](../../../../config/errors.py) handles only `PermissionDenied` and `Http404` of POST requests: it adds an error message and redirects back. Unexpected errors keep the 500 page.

Back means the page the request came from. Browsers send its address in the **`Referer`** header (spelled with one "r" since the HTTP standard of 1996). Any client can write any header, so `_return_url()` trusts it only after three checks: `url_has_allowed_host_and_scheme()` says it is this site, `resolve()` finds a view of this site for its path, and the user is still a member of the project in that path. When a form page posted to itself, such as the transition page, opening it again would fail the same way, so the user goes to its task or project page. Without a usable `Referer` the user goes to the project list.

The page behind `Referer` can need more than membership. A draft's editor who lost the right to edit while the task edit page was open, and then pressed a button that posts elsewhere, would be sent back to the edit page and get its 403 page. So the middleware remembers the address it returned to in the session (`RETURN_KEY`). `__call__()` takes it out of the session at the start of the next GET, so it covers only that one page; when that page raises `PermissionDenied` or `Http404`, `process_exception()` sends the user one level up: from a task page to the task, from a project page to the project. The error message is still waiting in the session, so the dialog opens there.

## Custom error pages

With `DEBUG = True`, Django shows detailed debug pages. With `DEBUG = False`, it looks for templates named after the status code in the template folders: `404.html`, `403.html`, `400.html`, and `500.html`. The project keeps them in [templates/](../../../../templates/), extending `base.html`, so errors look like the rest of the site. No view code is needed.

Two of them are special:

- `500.html` is rendered **without a request context**: no `user`, no messages. The server error may have come from the database or from the context itself, so Django renders the page with as little as possible.
- `403_csrf.html` is shown when a POST form has no valid CSRF token, for example after the page stayed open for a long time. Django's CSRF failure view also renders it without the user.

`base.html` puts the user links into `{% block nav_links %}`, and these two pages replace the block with a single Projects link. Otherwise a signed-in user would see "Log in" there.

Tests run with `DEBUG = False`, so they see these templates. A test of the 500 page needs `Client(raise_request_exception=False)`: by default the test client re-raises the view's exception to show it in the test output instead of returning the page. See [config/tests.py](../../../../config/tests.py).

## Built-in class-based views

Django ships views for login, logout, password change, and password reset. They are classes; `as_view()` turns a class into a view function, and its arguments replace class attributes:

```python
auth_views.LoginView.as_view(template_name="accounts/login.html", extra_context={"title": "Log in"})
```

See [Authentication](django-auth.md) for what each one does.

A class-based view accepts every method it has a handler for. `View` answers OPTIONS on its own and HEAD like GET, and a form view answers PUT like POST. The same decorators as on function views narrow them, wrapped around the view in [accounts/urls.py](../../../../accounts/urls.py):

```python
require_GET(auth_views.PasswordResetDoneView.as_view(template_name="accounts/message.html"))
```

The class attribute `http_method_names`, passed to `as_view()`, would do the same inside the class, but `PasswordResetConfirmView` answers an invalid link before it checks the method. A decorator runs before the view, so nothing inside can skip it.

## Checking every URL

`get_resolver().url_patterns` is the site's URL list: a `URLPattern` is one URL with its view and name, a `URLResolver` is an `include()` with its own list. [config/test_urls.py](../../../../config/test_urls.py) walks it and compares the names with a table of methods and access, so a new URL fails the test until it gets a row. Parametrized tests then send every method to every URL with `client.generic(method, url)`.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/http/urls/
- https://docs.djangoproject.com/en/6.1/topics/http/views/
- https://docs.djangoproject.com/en/6.1/ref/contrib/messages/
