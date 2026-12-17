# Forms

A Django **form** describes input fields, renders them as HTML, and checks submitted data. Forms are in [accounts/forms.py](../../../../accounts/forms.py).

## Declaring and using a form

```python
class RegistrationForm(forms.Form):
    username = forms.CharField(max_length=150)
    password = forms.CharField(widget=forms.PasswordInput)
    password_confirm = forms.CharField(label="Repeat password", widget=forms.PasswordInput)
```

```python
form = RegistrationForm(request.POST or None)
if request.method == "POST" and form.is_valid():
    form.cleaned_data["username"]
```

- A form created with data is **bound**; without data (`None`) it is **unbound** and only renders empty fields. `request.POST or None` gives an unbound form on GET.
- `is_valid()` runs every field's checks. Valid values go to `cleaned_data`, already converted to Python types; errors go to `form.errors` and are shown next to the fields.
- A **widget** decides the HTML: `PasswordInput` renders `<input type="password">`.

## Checks across fields

```python
def clean(self):
    cleaned = super().clean()
    if cleaned.get("password") != cleaned.get("password_confirm"):
        self.add_error("password_confirm", "The passwords do not match.")
    return cleaned
```

`clean()` runs after the field checks and sees all values. Matching two password inputs is a form concern: it protects against typos and is not a business rule.

## Forms and services

The project keeps rules in services, so forms check only the shape of input (required, length, email format). Rules such as "username is taken" or "the project is closed" are raised by the service as `ValidationError`, and the view passes them to one helper, `show_error()` in [config/errors.py](../../../../config/errors.py):

```python
except ValidationError as e:
    show_error(request, e, form)
```

The view then renders the form again, so the typed values stay. A plain error opens in the error dialog over the page. When the error is a dictionary keyed by field names (`{"username": [...], "password": [...]}`), the helper calls `form.add_error(None, e)`, which puts each message under its field. This is why `register_user()` uses the same names as the form fields.

`forms.Form` is used instead of `ModelForm`: a `ModelForm` writes values into the model instance during `is_valid()` and offers `form.save()`, which would bypass the service.

## Fields that depend on data

Some forms need fields that depend on the object: the transition form asks for a developer only for Draft → To do, and the list of developers depends on the project. Such fields are added in `__init__`, after `super().__init__()` has created the declared ones:

```python
class TesterForm(forms.Form):
    def __init__(self, *args, task, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tester"] = forms.ModelChoiceField(
            role_holders(task.project, Role.TESTER), required=False, empty_label="No tester"
        )
```

- `task` after `*args` is a **keyword-only argument**: it must be passed as `TesterForm(data, task=task)`, so it cannot be confused with the form data.
- `ModelChoiceField` renders a `<select>` from a queryset. The browser sends the user's ID; `is_valid()` checks that the ID is **in the queryset** and puts the `User` object into `cleaned_data`. A forged ID of someone outside the project fails validation before the service runs.
- `empty_label` is the text of the empty option, and the empty option means `None`. With `required=False` it is a valid choice, which the project uses for "the pool" or "no tester". `empty_label=None` removes the empty option.

## Customizing a built-in form

```python
class VerifiedEmailPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        return (user for user in super().get_users(email) if user.email_verified_at)
```

`PasswordResetForm.get_users()` finds the active users with the given email. The subclass keeps that logic (`super()`) and drops users whose email is not verified. Overriding one method is safer than rewriting the whole form.

## Labels of model choices

`ModelChoiceField` shows each object as `str(obj)`. To show something else, subclass the field and override `label_from_instance()`:

```python
class MemberChoiceField(forms.ModelChoiceField):
    def __init__(self, queryset, *, project, **kwargs):
        super().__init__(queryset, **kwargs)
        self.members = member_directory(project)

    def label_from_instance(self, user):
        return self.members[user.pk].label
```

The submitted value is still the primary key, so validation and `cleaned_data` do not change; only the visible text does. In [projects/forms.py](../../../../projects/forms.py) the label is the member name from the project, such as `Member 2`.

## Two forms on one page

A form gives each input the id `id_<field name>`, and its `<label for="...">` points to that id. When two forms on one page have a field with the same name, both inputs get the same id, and a click on either label opens the first one on the page. `auto_id` changes the pattern for one form:

```python
TaskAttachmentForm(auto_id="id_attachment_%s")  # renders id="id_attachment_files"
```

`%s` is replaced with the field name. The field name, and so `request.POST` and `request.FILES`, stay the same. The task page in [tasks/views.py](../../../../tasks/views.py) does this for its upload form, because the comment form below it also has a `files` field.

## Checkboxes

A browser sends a checkbox only when it is checked, as `name=on`; an unchecked box is missing from `request.POST`. A `BooleanField(required=False)` reads a missing box as `False`, so the form always knows all switches. With `required=True`, the default, an unchecked box would be an error: Django would demand that it is checked, as for an "I agree" box. The email switches in [accounts/forms.py](../../../../accounts/forms.py) use `required=False` and save every switch at once.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/forms/
- https://docs.djangoproject.com/en/6.1/ref/forms/validation/
