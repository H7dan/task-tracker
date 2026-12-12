# Транзакции и блокировки строк

**Транзакция** объединяет изменения в базе так, что выполняются либо все, либо ни одно. Правила проекта о транзакциях и порядке блокировок описаны в [Architecture](../../../architecture.md#transactions-and-locking).

## `transaction.atomic`

```python
@transaction.atomic
def set_email(actor, email): ...
```

Вся функция выполняется в одной транзакции. Если она выбрасывает исключение, все изменения откатываются; если возвращает результат, всё фиксируется. Его также можно использовать как `with transaction.atomic():` вокруг блока.

## Точки сохранения (savepoints)

Блоки `atomic` можно вкладывать. Внутренний создаёт **savepoint** — отметку внутри внешней транзакции, к которой можно откатиться, не отменяя всю транзакцию.

Это важно для повторных попыток. В PostgreSQL после любой ошибки внутри транзакции она ломается: каждый следующий запрос падает с «current transaction is aborted». Поэтому [register_user()](../../../../accounts/services.py) оборачивает каждую попытку вставки:

```python
for attempt in range(1, ACCOUNT_CODE_ATTEMPTS + 1):
    try:
        with transaction.atomic():  # savepoint
            user.save()
        return user
    except IntegrityError:
        ...
        user.account_code = generate_account_code()
```

Неудачная вставка откатывается только до savepoint, и следующая попытка ещё может выполниться. Без внутреннего `atomic` повтор работал бы сам по себе, но ломался бы, когда сервис вызывают внутри другой транзакции, например в тесте.

## `IntegrityError`

База выбрасывает его, когда строка нарушает ограничение, например при дубликате `account_code` или `username`. Проверки в Python вроде `full_clean()` выполняются до вставки, но между проверкой и вставкой другой запрос может записать то же значение. Надёжно только ограничение в базе, поэтому сервис ловит `IntegrityError`, выясняет, какое значение совпало, и либо сообщает «логин занят», либо генерирует новый код.

## `select_for_update`

```python
user = User.objects.select_for_update().filter(pk=data["user_id"]).first()
```

`SELECT … FOR UPDATE` блокирует выбранные строки до конца транзакции. Другая транзакция, которая хочет изменить или заблокировать ту же строку, ждёт.

В `verify_email()` это закрывает щель: без блокировки пользователь мог бы сменить email между «email токена равен текущему» и «отметить подтверждённым», и новый, неподтверждённый email был бы отмечен подтверждённым. `select_for_update()` работает только внутри `atomic`; вне его Django выбрасывает ошибку.

## Что почитать

- https://docs.djangoproject.com/en/6.1/topics/db/transactions/
- https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS
