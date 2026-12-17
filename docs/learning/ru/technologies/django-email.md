# Отправка писем

Правила писем (что и когда отправляется) описаны в [Architecture](../../../architecture.md#email). Эта заметка объясняет механику.

## Отправка

```python
body = render_to_string("accounts/emails/verify_email.txt", {"user": user, "url": url, "days": 3})
send_mail("Confirm your email", body, None, [user.email])
```

- `render_to_string()` рисует шаблон в строку так же, как рисуются страницы.
- `send_mail(subject, body, from_email, recipients)`: `None` в качестве отправителя означает `DEFAULT_FROM_EMAIL` из настроек.
- Ссылка должна быть абсолютной (`http://…/accounts/verify-email/…/`), потому что её открывают из почтовой программы. У сервиса нет запроса, из которого можно взять домен, поэтому он использует настройку `SITE_URL`. У представления сброса пароля Django запрос есть, и оно берёт домен из него.

## Бэкенды

**Бэкенд** решает, куда на самом деле уходит письмо. В Django 6.1 он настраивается через `MAILERS` (см. [шаг 1.1](../steps/1.1-project-skeleton.md#настройка-почты)):

| Бэкенд | Куда идут письма | Где используется |
|---|---|---|
| `console.EmailBackend` | Печатаются в терминале `runserver` | Разработка |
| `locmem.EmailBackend` | Список Python `django.core.mail.outbox` | Тесты (включается автоматически) |
| SMTP | Настоящий почтовый провайдер | Продакшен (Phase 3) |

## Отправка после commit

```python
actor.save(update_fields=["email", "email_verified_at"])
transaction.on_commit(lambda: send_verification_email(actor))
```

`transaction.on_commit()` откладывает функцию до фиксации (commit) текущей транзакции. Если дальше в той же транзакции что-то упадёт и всё откатится, функция не запустится, и письмо не опишет изменение, которого не было. Письмо нельзя «отозвать», а изменение в базе можно откатить. Вне транзакции функция запускается сразу.

`lambda: …` создаёт маленькую функцию без имени. Она нужна, потому что `on_commit` ждёт функцию, которую вызовет позже, а не результат её вызова сейчас.

## Письма в тестах

- Фикстура `mailoutbox` даёт список отправленных писем; в начале каждого теста он пуст.
- В тестах каждый тест идёт внутри транзакции, которая никогда не фиксируется, поэтому функции `on_commit` никогда бы не запустились. Фикстура `django_capture_on_commit_callbacks(execute=True)` запускает их в конце своего блока `with`. С `execute=False` она только собирает их, и тест может проверить, что до commit ничего не отправлено.

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/email/
- https://docs.djangoproject.com/en/6.1/topics/db/transactions/#performing-actions-after-commit
