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

### Locking only your own row: `of`

`select_for_update()` locks every row the query reads, including rows joined by `select_related()`. In PostgreSQL this

```python
Task.objects.select_for_update().select_related("project").get(pk=task.pk)
```

locks the task **and its project**, so every task change in the project would wait for the others. `select_for_update(of=("self",))` locks only the rows of the queried model, while `select_related` still loads the project in the same query. The task services in [tasks/services.py](../../../../tasks/services.py) use it.

### Lock order

`accept_invitation()` locks two rows: the invitation, then the invitee. When two transactions lock the same rows in different orders, each can hold one row and wait for the other forever: a **deadlock**. PostgreSQL detects it and aborts one of them. A fixed order, written down in [Architecture](../../../architecture.md#transactions-and-locking), prevents it.

## Testing a race

A normal pytest-django test runs inside one transaction that is rolled back at the end, so a second connection would not see its rows. A race needs real commits and real parallel connections:

- `@pytest.mark.django_db(transaction=True)` commits to the test database and empties the tables after the test. It is slower, so only race tests use it.
- Each thread gets its own database connection; Django opens one per thread automatically. The thread closes it at the end, otherwise the test database cannot be dropped.
- A `threading.Barrier` releases the threads at the same moment. Connecting is slow, so the threads connect **before** the barrier.
- A race may or may not happen on a given run. The test widens the window with a short pause inside the service, between the check and the write, so that without the lock the race happens every time.

Always check that such a test can fail: remove the lock, run the test several times, and put the lock back. See [projects/tests/test_concurrency.py](../../../../projects/tests/test_concurrency.py).

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/db/transactions/
- https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS
