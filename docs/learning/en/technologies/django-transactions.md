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

Sometimes the joined lock is exactly what is needed. `_locked_memberships()` in [projects/services.py](../../../../projects/services.py) locks a membership **with** its project on purpose: ownership transfer locks the project too, so a transfer and the removal of the new owner can never both pass their checks. Such a lock is invisible in the code, so it has a docstring that explains it and a race test that fails when someone adds `of=` (step 1.11).

### Lock order

`accept_invitation()` locks two rows: the invitation, then the invitee. When two transactions lock the same rows in different orders, each can hold one row and wait for the other forever: a **deadlock**. PostgreSQL detects it and aborts one of them. A fixed order, written down in [Architecture](../../../architecture.md#transactions-and-locking), prevents it.

### A row the query does not find yet

`select_for_update()` locks the rows the query finds. It cannot lock a row that does not match **yet**. In PostgreSQL's default isolation level, READ COMMITTED, each query sees only data committed before it started.

Step 1.7 met this. A removal locks the membership and then the member's tasks: `assignee = dev OR developer = dev OR tester = dev`. A claim that is running at the same time has already checked that `dev` is a member but has not written `assignee = dev` yet. The removal's query does not find that task, releases nothing, and commits; then the claim writes, and the task ends up on a removed member.

The fix is a **coordination row**: one row both sides lock before doing anything else. The task services lock the memberships of the users who may join the task (`_lock_memberships()` in [tasks/services.py](../../../../tasks/services.py)), then the task. The removal locks the same membership first. Now one of them waits for the other:

- the removal goes first: the claim then sees a removed member and refuses;
- the claim goes first: the removal's query runs after the commit and finds the task.

Both sides lock in the same order, membership then task, so there is no deadlock.

### One lock for a whole project

A lock makes another transaction wait only when both lock **the same row**. When every service picks its own rows (a task here, a membership there, the project for closing), two operations queue up only if their rows happen to overlap, and each pair has to be checked by hand. Step 2.2 found two pairs that missed each other: a comment locked the task, while project closing locked the project and a removal locked the membership with its project. Nothing waited, so a comment could land in a project closed a moment earlier, or from a member removed a moment earlier.

The rule from step 2.2 ([Architecture](../../../architecture.md#transactions-and-locking)): every write inside a project first locks **the project row**. All writes to one project meet at that row and run one at a time, like a queue; writes to different projects do not wait for each other. A separate job queue (Redis, Celery) would give the same order with more infrastructure, and the form would still have to wait for the result to show an error.

```python
project = Project.objects.select_for_update().get(pk=task.project_id)  # the queue of the project
task = lock_task(task)  # then the rows of the operation itself
```

## Testing a race

A normal pytest-django test runs inside one transaction that is rolled back at the end, so a second connection would not see its rows. A race needs real commits and real parallel connections:

- `@pytest.mark.django_db(transaction=True)` commits to the test database and empties the tables after the test. It is slower, so only race tests use it.
- Each thread gets its own database connection; Django opens one per thread automatically. The thread closes it at the end, otherwise the test database cannot be dropped.
- A `threading.Barrier` releases the threads at the same moment. Connecting is slow, so the threads connect **before** the barrier.
- A race may or may not happen on a given run. The test widens the window with a short pause inside the service, between the check and the write, so that without the lock the race happens every time.

Always check that such a test can fail: remove the lock, run the test several times, and put the lock back. See [projects/tests/test_concurrency.py](../../../../projects/tests/test_concurrency.py) and [tasks/tests/test_concurrency.py](../../../../tasks/tests/test_concurrency.py); the latter pauses in `Task.save`, which every task service reaches only after all its checks.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/db/transactions/
- https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS
