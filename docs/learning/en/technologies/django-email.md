# Sending Email

The email rules (what is sent and when) are in [Architecture](../../../architecture.md#email). This note explains the mechanics.

## A message with two versions

```python
message = EmailMultiAlternatives(subject=email.subject, body=email.text_body, to=[address])
message.attach_alternative(email.html_body, "text/html")
message.send()
```

- `EmailMultiAlternatives` builds one email with several versions of the same content. `body` is the plain text; `attach_alternative()` adds the HTML version. A mail program shows the version it can display best: HTML in most programs, plain text in the rest.
- No sender is given, so Django uses `DEFAULT_FROM_EMAIL` from settings.
- Links must be absolute (`http://…/accounts/verify-email/…/`), because they are opened from a mail program. A service has no request to take the domain from, so it uses the `SITE_URL` setting. Django's password reset view does have a request and takes the domain from it.
- `send_mail(subject, body, from_email, recipients)` is a shortcut for a text-only message; the project used it until step 4.1.

## One layout for every email

Emails are templates like pages, with the same inheritance ([Templates](django-templates.md)):

```text
templates/emails/base.html, base.txt              content + footer "Task Manager"
  templates/emails/notification.html, .txt        + "Change which emails you receive:" link
    projects/emails/member_left.html, .txt        the content block
  accounts/emails/verify_email.html, .txt         the content block, no preferences link
```

- **Inline styles.** Mail programs ignore `<style>` blocks and style sheets in many cases, so every element carries its own `style="…"`. The colors are copied from the light theme of `site.css`.
- **Autoescaping.** In the HTML version every value is escaped as on pages, so a project named `<b>X</b>` shows as text. The plain-text version is not HTML, so `base.txt` wraps everything in `{% autoescape off %}`; blocks of child templates are rendered inside it, so children need no tag of their own.
- `{% include "emails/_button.html" with url=url label="Confirm email" %}` draws the one main link of an email as a button, followed by the address as text for programs that block links.
- Password reset is sent by Django's own view: `html_email_template_name` gives it the HTML template next to the text one.

## Backends and MAILERS

A **backend** decides where a message actually goes. Django 6.1 configures it with `MAILERS`, a dictionary of named mailers like `DATABASES`:

```python
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": ...,
            "port": ...,
            "username": ...,
            "password": ...,
            "use_tls": ...,
            "timeout": ...,
        },
    },
}
```

| Backend | Where messages go | Used in |
|---|---|---|
| SMTP | Mailpit in development, a mail provider in production | Development and production |
| `locmem.EmailBackend` | A Python list `django.core.mail.outbox` | Tests (pytest-django switches it on) |

**SMTP** (Simple Mail Transfer Protocol) is the protocol mail servers use to accept email. Every value comes from an environment variable, so production only changes `.env`. `timeout` limits how long a send waits for a server that does not answer; without it, the page that sends the email would hang with the server.

## Mailpit

Mailpit is a **mail catcher**: an SMTP server for development that accepts every email and delivers none. It runs in [Docker Compose](docker-compose.md) and shows what arrived at http://localhost:8025, with the HTML version, the plain text, and the raw message. So development sends real SMTP, as production will, and no email can reach a real person by mistake.

## The outbox

Sending right after the commit has a weak spot: if the mail server is down at that moment, the email is lost. The outbox keeps it in the database until it is sent.

```python
email = OutgoingEmail.objects.create(
    user=user, kind=kind, subject=..., text_body=..., html_body=...
)
transaction.on_commit(lambda: deliver(email.pk))
```

1. `queue_email` creates the row inside the transaction of the change. A rolled-back change takes its email with it.
2. `transaction.on_commit()` delays a function until the current transaction is committed. Outside a transaction it runs at once. `lambda: …` creates a small function without a name, because `on_commit` needs a function to call later, not the result of calling it now.
3. `deliver` sends the email and deletes the row. A failed send keeps the row, counts the attempt, and logs a warning; the page still works, because the change is already saved.
4. `manage.py send_pending_emails` tries the rows that are left. The Docker image of Phase 5 runs it every 5 minutes in a background loop.

### One failure stops the batch

When the mail server does not answer, every send waits for the whole `timeout`. A commit that queued six emails would then hang for six timeouts. So the emails of one commit, and of one run of the command, form a **batch** (`_Batch` in [notifications/services.py](../../../../notifications/services.py)): after the first failed send, the rest are not tried and wait for the next run. Only a failure of the mail server stops the batch; an email dropped because its address changed does not, so `_deliver` returns one of three outcomes: sent, failed, or skipped.

The emails queued by one commit find their batch through `threading.local()`: an object whose attributes each thread sees separately, so two requests served at once in two threads never share a batch. A batch that has started sending is closed; the next email queued in the thread starts a new one.

The row stores the rendered subject and bodies, but not the address: `deliver` reads it from the user at send time, so an email changed in the meantime is never written to. The same check, `_address`, runs when the email is queued and again when it is sent, because a retry may come days later: by then the user may have switched the kind off or been deactivated.

### Two senders, one email

The request (after its commit) and the command may pick up the same row at the same moment. `deliver` locks it first:

```python
OutgoingEmail.objects.select_for_update(skip_locked=True, of=("self",)).filter(pk=email_id).first()
```

`select_for_update()` locks the row until the transaction ends ([Transactions and row locks](django-transactions.md)). Normally a second locker waits; `skip_locked=True` makes it skip the row instead, so the query finds nothing and the second sender gives up. One email is therefore never sent twice, and the command never waits for a slow send.

### Deleted objects lose their ID

After `email.delete()`, Django sets `email.pk` to `None`. Code that logs the email after deleting it would print `#None`, so the label is taken before the deletion.

### Headers have no line breaks

The subject is a header of the message, and headers are separated by line breaks. A name with a line break inside a subject could add a header of its own, such as `Bcc:`, which is called header injection. Django refuses such a subject with `BadHeaderError` when sending, so the email would fail on every attempt. `queue_email` joins the words of the subject with single spaces first, so a project name with a line break gives an ordinary subject.

## Management commands

`manage.py send_pending_emails` is a file `notifications/management/commands/send_pending_emails.py` with a `Command` class. Django finds commands in the `management/commands/` folder of every installed application; `handle()` does the work and writes to `self.stdout`, which tests read with `call_command(..., stdout=StringIO())`.

## Testing email

- The `mailoutbox` fixture gives the list of sent messages; it is empty at the start of each test. `message.alternatives[0].content` is the HTML version.
- Every test runs inside a transaction that is never committed, so `on_commit` functions never run on their own. The `django_capture_on_commit_callbacks(execute=True)` fixture runs them when its `with` block ends. Without it, the outbox rows stay in the table, which lets a test inspect them.
- A failed send is simulated by replacing `EmailMultiAlternatives.send` with a function that raises `SMTPException` (`monkeypatch`).
- The skipped lock needs two real transactions: the test holds the lock in one and calls `deliver` from a thread, which has its own database connection (`django_db(transaction=True)`).

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/email/
- https://docs.djangoproject.com/en/6.1/topics/db/transactions/#performing-actions-after-commit
- https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-for-update
- https://mailpit.axllent.org/docs/
