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

Until step 2.6 one helper used the joined lock on purpose: it locked a membership **with** its project, so ownership transfer, which locks the project too, and the removal of the new owner could never both pass their checks. Such a lock is invisible in the code; it needed a docstring and a race test that fails when someone adds `of=` (step 1.11). Since step 2.6 the project is locked explicitly by `lock_project()` first, so every other query uses `of=("self",)`: a lock you can see is easier to keep.

### Lock order

When two transactions lock the same rows in different orders, each can hold one row and wait for the other forever: a **deadlock**. PostgreSQL detects it and aborts one of them. A fixed order, written down in [Architecture](../../../architecture.md#transactions-and-locking), prevents it: every write in a project locks the project first and its own rows after it. Before step 2.6, `accept_invitation()` locked the invitation first and the project last, while `revoke_invitation()` would have needed the opposite order; with the project first in both, they cannot deadlock.

### A row the query does not find yet

`select_for_update()` locks the rows the query finds. It cannot lock a row that does not match **yet**. In PostgreSQL's default isolation level, READ COMMITTED, each query sees only data committed before it started.

Step 1.7 met this. A removal locks the membership and then the member's tasks: `assignee = dev OR developer = dev OR tester = dev`. A claim that is running at the same time has already checked that `dev` is a member but has not written `assignee = dev` yet. The removal's query does not find that task, releases nothing, and commits; then the claim writes, and the task ends up on a removed member.

The fix is a **coordination row**: one row both sides lock before doing anything else. Step 1.7 used the memberships of the users who may join the task; since step 2.6 it is the project row (next section), which the claim and the removal both lock first. Now one of them waits for the other:

- the removal goes first: the claim then sees a removed member and refuses;
- the claim goes first: the removal's query runs after the commit and finds the task.

### One lock for a whole project

A lock makes another transaction wait only when both lock **the same row**. When every service picks its own rows (a task here, a membership there, the project for closing), two operations queue up only if their rows happen to overlap, and each pair has to be checked by hand. Step 2.2 found two pairs that missed each other: a comment locked the task, while project closing locked the project and a removal locked the membership with its project. Nothing waited, so a comment could land in a project closed a moment earlier, or from a member removed a moment earlier.

The rule from step 2.2 ([Architecture](../../../architecture.md#transactions-and-locking)): every write inside a project first locks **the project row**. All writes to one project meet at that row and run one at a time, like a queue; writes to different projects do not wait for each other. A separate job queue (Redis, Celery) would give the same order with more infrastructure, and the form would still have to wait for the result to show an error.

Step 2.6 brought every Phase 1 service under the rule through two functions: `lock_project(project)` in [projects/access.py](../../../../projects/access.py) and `lock_task(task)` in [tasks/services.py](../../../../tasks/services.py), which locks the project and then the task. A new service calls one of them on its first line and does not have to work out which rows its races go through.

```python
def lock_task(task):
    project = lock_project(task.project)  # the queue of the project
    task = Task.objects.select_for_update(of=("self",)).get(pk=task.pk)  # then the operation's row
    task.project = project
    return task
```

Rows read **after** the lock are current: in READ COMMITTED each query sees what was committed before it started, and the previous write of the project has committed by then. That is why the services read the task and the membership again after `lock_project()` instead of trusting the objects the view passed in.

#### Why not a lock service that locks only the rows it needs

A service that takes a list of rows and locks only those would let unrelated writes to one project run in parallel. It does not remove the hard part: deciding which rows a write depends on. Almost every write checks that the project is open (the project row) and that the actor is a member (the membership row), and a write can depend on a row that does not exist yet, such as a draft created during its creator's removal. Forgetting a row in such a service is the same bug as forgetting a lock today. A write holds the project lock for milliseconds, so the queue costs nothing at the size of a team.

If waiting on the project lock ever shows up in measurements, PostgreSQL has two ready tools:

- `FOR SHARE` on the project for ordinary writes, which many transactions can hold at once, and `FOR UPDATE` only for closing, removal, and transfer; a transaction must never upgrade its own shared lock, or two of them deadlock;
- the `SERIALIZABLE` isolation level, where PostgreSQL itself aborts one of two conflicting transactions and the application retries it; no manual locks, but every write must be safe to repeat.

## Testing a race

A normal pytest-django test runs inside one transaction that is rolled back at the end, so a second connection would not see its rows. A race needs real commits and real parallel connections:

- `@pytest.mark.django_db(transaction=True)` commits to the test database and empties the tables after the test. It is slower, so only race tests use it.
- Each thread gets its own database connection; Django opens one per thread automatically. The thread closes it at the end, otherwise the test database cannot be dropped.
- A `threading.Barrier` releases the threads at the same moment. Connecting is slow, so the threads connect **before** the barrier.
- A race may or may not happen on a given run. The test widens the window with a short pause inside the service, between the check and the write, so that without the lock the race happens every time.

Always check that such a test can fail: remove the lock, run the test several times, and put the lock back. See [projects/tests/test_concurrency.py](../../../../projects/tests/test_concurrency.py) and [tasks/tests/test_concurrency.py](../../../../tasks/tests/test_concurrency.py). `write_during()` from step 2.6 pauses a write in its closed-project check, after its permission checks, and starts the closing or the removal 0.1 seconds later, inside that pause; only the first call pauses, so the project change itself is not slowed.

## Further reading

- https://docs.djangoproject.com/en/6.1/topics/db/transactions/
- https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS
