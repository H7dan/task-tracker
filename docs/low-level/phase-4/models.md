# Phase 4: Models

Field types for Phase 4. Business rules are defined in [Data model](../../data-model.md) and [Email notifications](../../requirements.md#email-notifications-phase-4); the sending design is in [Architecture](../../architecture.md#email). Conventions from [Phase 1 models](../phase-1/models.md) apply.

## accounts.User

Implemented in step 4.2: six `notify_*` email switches in [accounts/models.py](../../../accounts/models.py), on by default.

## notifications.OutgoingEmail

Implemented in steps 4.1 and 4.2: [notifications/models.py](../../../notifications/models.py), with `MAX_ATTEMPTS`, `MAX_AGE`, and `PREFERENCE_FIELDS`, which maps every notification kind to its switch. All kinds exist, including `comment`, which step 4.3 starts sending; `verify_email` has no switch.

## comments.TaskSubscription

Step 4.3.

| Field | Type |
|---|---|
| `task` | `ForeignKey(Task, on_delete=PROTECT, related_name="subscriptions")` |
| `user` | `ForeignKey(User, on_delete=PROTECT, related_name="task_subscriptions")` |
| `created_at` | `DateTimeField(auto_now_add=True)` |

Constraint: `UniqueConstraint(fields=["task", "user"], name="task_subscription_unique")`; its index also serves lookups by task.

## audit.AuditEvent

No new event types: preferences, follows, and outgoing emails are not audited ([Data model](../../data-model.md#tasksubscription-phase-4)).
