# Phase 4: Models

Field types for Phase 4. Business rules are defined in [Data model](../../data-model.md) and [Email notifications](../../requirements.md#email-notifications-phase-4); the sending design is in [Architecture](../../architecture.md#email). Conventions from [Phase 1 models](../phase-1/models.md) apply.

## accounts.User

Implemented in step 4.2: six `notify_*` email switches in [accounts/models.py](../../../accounts/models.py), on by default.

## notifications.OutgoingEmail

Implemented in steps 4.1 and 4.2: [notifications/models.py](../../../notifications/models.py), with `MAX_ATTEMPTS`, `MAX_AGE`, and `PREFERENCE_FIELDS`, which maps every notification kind to its switch. `verify_email` has no switch.

## comments.TaskSubscription

Implemented in step 4.3: [comments/models.py](../../../comments/models.py), with the unique `(task, user)` constraint `task_subscription_unique`, whose index also serves lookups by task.

## audit.AuditEvent

No new event types: preferences, follows, and outgoing emails are not audited ([Data model](../../data-model.md#tasksubscription-phase-4)).
