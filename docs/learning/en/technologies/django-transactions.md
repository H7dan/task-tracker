# Transactions and Row Locks

A **transaction** groups database changes so they either all happen or none do. The project's rules for transactions and lock order are in [Architecture](../../../architecture.md#transactions-and-locking).

## `transaction.atomic`

```python
@transaction.atomic
def set_email(actor, email): ...
```

The whole function runs in one transaction. If it raises an exception, every change is rolled back; if it returns, everything is committed. It can also be used as `with transaction.atomic():` around a block.

## Savepoints

`atomic` blocks can be nested. The inner one creates a **savepoint**: a mark inside the outer transaction that can be rolled back to without cancelling the whole transaction.

This matters for retries. In PostgreSQL, after any error inside a transaction, the transaction is broken: every following query fails with "current transaction is aborted". [register_user()](../../../../accounts/services.py) therefore wraps each insert attempt:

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

A failed insert rolls back only to the savepoint, and the next attempt can still run. Without the inner `atomic` the retry would work alone but fail when the service is called inside another transaction, for example in a test.

## `IntegrityError`

The database raises it when a row breaks a constraint, for example a duplicate `account_code` or `username`. Python checks such as `full_clean()` run before the insert, but between the check and the insert another request may write the same value. Only the database constraint is reliable, so the service catches `IntegrityError`, finds out which value collided, and either reports "username taken" or generates a new code.

## `select_for_update`

```python
user = User.objects.select_for_update().filter(pk=data["user_id"]).first()
```

`SELECT … FOR UPDATE` locks the selected rows until the transaction ends. Another transaction that wants to change or lock the same row waits.

In `verify_email()` this closes a gap: without the lock, the user could change the email between "the token email equals the current email" and "mark it verified", and the new, unconfirmed email would be marked verified. `select_for_update()` works only inside `atomic`; outside it Django raises an error.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/db/transactions/
- https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS
