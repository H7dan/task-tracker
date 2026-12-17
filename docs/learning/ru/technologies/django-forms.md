# Формы

**Форма** Django описывает поля ввода, выводит их в HTML и проверяет отправленные данные. Формы лежат в [accounts/forms.py](../../../../accounts/forms.py).

## Объявление и использование формы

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

- Форма, созданная с данными, **связанная** (bound); без данных (`None`) — **несвязанная** (unbound), она только рисует пустые поля. `request.POST or None` даёт несвязанную форму на GET.
- `is_valid()` запускает проверки всех полей. Правильные значения попадают в `cleaned_data`, уже приведённые к типам Python; ошибки — в `form.errors`, и они показываются рядом с полями.
- **Виджет** определяет HTML: `PasswordInput` выводит `<input type="password">`.

## Проверки между полями

```python
def clean(self):
    cleaned = super().clean()
    if cleaned.get("password") != cleaned.get("password_confirm"):
        self.add_error("password_confirm", "The passwords do not match.")
    return cleaned
```

`clean()` выполняется после проверок полей и видит все значения. Совпадение двух вводов пароля — забота формы: это защита от опечаток, а не бизнес-правило.

## Формы и сервисы

Проект держит правила в сервисах, поэтому формы проверяют только вид ввода (обязательность, длину, формат email). Правила вроде «логин занят» или «проект закрыт» сервис выбрасывает как `ValidationError`, а представление передаёт их одному помощнику — `show_error()` в [config/errors.py](../../../../config/errors.py):

```python
except ValidationError as e:
    show_error(request, e, form)
```

Затем представление снова отрисовывает форму, поэтому введённые значения сохраняются. Обычная ошибка открывается в диалоге поверх страницы. Когда ошибка — словарь с ключами-именами полей (`{"username": [...], "password": [...]}`), помощник вызывает `form.add_error(None, e)`, и тот кладёт каждое сообщение под своё поле. Поэтому `register_user()` использует те же имена, что и поля формы.

Используется `forms.Form`, а не `ModelForm`: `ModelForm` записывает значения в объект модели во время `is_valid()` и предлагает `form.save()`, который обошёл бы сервис.

## Поля, зависящие от данных

Некоторым формам нужны поля, зависящие от объекта: форма перехода спрашивает разработчика только для Draft → To do, а список разработчиков зависит от проекта. Такие поля добавляются в `__init__`, после того как `super().__init__()` создал объявленные:

```python
class TesterForm(forms.Form):
    def __init__(self, *args, task, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tester"] = forms.ModelChoiceField(
            role_holders(task.project, Role.TESTER), required=False, empty_label="No tester"
        )
```

- `task` после `*args` — **только именованный аргумент** (keyword-only): его нужно передавать как `TesterForm(data, task=task)`, поэтому его нельзя перепутать с данными формы.
- `ModelChoiceField` рисует `<select>` из queryset. Браузер отправляет ID пользователя; `is_valid()` проверяет, что ID **есть в queryset**, и кладёт объект `User` в `cleaned_data`. Подделанный ID человека не из проекта не пройдёт проверку ещё до вызова сервиса.
- `empty_label` — текст пустого варианта, а пустой вариант означает `None`. При `required=False` это допустимый выбор; проект использует его для «пула» или «без тестировщика». `empty_label=None` убирает пустой вариант.

## Доработка встроенной формы

```python
class VerifiedEmailPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        return (user for user in super().get_users(email) if user.email_verified_at)
```

`PasswordResetForm.get_users()` находит активных пользователей с указанным email. Подкласс сохраняет эту логику (`super()`) и отбрасывает пользователей с неподтверждённым email. Переопределить один метод безопаснее, чем переписать всю форму.

## Подписи вариантов из модели

`ModelChoiceField` показывает каждый объект как `str(obj)`. Чтобы показать другое, наследуйте поле и переопределите `label_from_instance()`:

```python
class MemberChoiceField(forms.ModelChoiceField):
    def __init__(self, queryset, *, project, **kwargs):
        super().__init__(queryset, **kwargs)
        self.members = member_directory(project)

    def label_from_instance(self, user):
        return self.members[user.pk].label
```

Отправляемое значение — по-прежнему первичный ключ, поэтому проверка и `cleaned_data` не меняются; меняется только видимый текст. В [projects/forms.py](../../../../projects/forms.py) подпись — имя участника в проекте, например `Member 2`.

## Две формы на одной странице

Форма даёт каждому полю ввода id вида `id_<имя поля>`, а её `<label for="...">` ссылается на этот id. Если у двух форм на одной странице есть поле с одинаковым именем, оба поля получают одинаковый id, и клик по любой из подписей открывает первое поле на странице. `auto_id` меняет шаблон id для одной формы:

```python
TaskAttachmentForm(auto_id="id_attachment_%s")  # выводит id="id_attachment_files"
```

`%s` заменяется именем поля. Само имя поля, а значит и `request.POST` и `request.FILES`, не меняется. Так сделано для формы загрузки на странице задачи в [tasks/views.py](../../../../tasks/views.py): у формы комментария ниже тоже есть поле `files`.

## Чекбоксы

Браузер отправляет чекбокс, только когда он отмечен, в виде `name=on`; неотмеченного чекбокса в `request.POST` просто нет. `BooleanField(required=False)` читает отсутствующий чекбокс как `False`, поэтому форма всегда знает все переключатели. С `required=True`, значением по умолчанию, неотмеченный чекбокс был бы ошибкой: Django требовал бы его отметить, как галочку «Я согласен». Переключатели писем в [accounts/forms.py](../../../../accounts/forms.py) используют `required=False` и сохраняют все переключатели сразу.

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/forms/
- https://docs.djangoproject.com/en/6.1/ref/forms/validation/
