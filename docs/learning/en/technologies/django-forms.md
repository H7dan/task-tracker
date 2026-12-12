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

The project keeps rules in services, so forms check only the shape of input (required, length, email format). Rules such as "username is taken" or "password is too weak" are raised by the service as `ValidationError`, and the view moves them into the form:

```python
except ValidationError as e:
    form.add_error(None, e)
```

When the error is a dictionary keyed by field names (`{"username": [...], "password": [...]}`), `add_error(None, e)` puts each message under its field. This is why `register_user()` uses the same names as the form fields.

`forms.Form` is used instead of `ModelForm`: a `ModelForm` writes values into the model instance during `is_valid()` and offers `form.save()`, which would bypass the service.

## Customizing a built-in form

```python
class VerifiedEmailPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        return (user for user in super().get_users(email) if user.email_verified_at)
```

`PasswordResetForm.get_users()` finds the active users with the given email. The subclass keeps that logic (`super()`) and drops users whose email is not verified. Overriding one method is safer than rewriting the whole form.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/forms/
- https://docs.djangoproject.com/en/6.1/ref/forms/validation/
