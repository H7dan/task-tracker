# Phase 4: Models

Field types for Phase 4. Business rules are defined in [Data model](../../data-model.md) and [Email notifications](../../requirements.md#email-notifications-phase-4); the sending design is in [Architecture](../../architecture.md#email). Conventions from [Phase 1 models](../phase-1/models.md) apply.

## accounts.User

Six `BooleanField(default=True)` email preference switches (step 4.2). The migration adds them as `True` for existing users.

| Field | Email |
|---|---|
| `notify_invitations` | Invitation |
| `notify_assignments` | Task assigned |
| `notify_rework` | Returned to rework |
| `notify_testing` | Ready for testing |
| `notify_comments` | New comment |
| `notify_member_left` | Member left |

## notifications.OutgoingEmail

Implemented in step 4.1: [notifications/models.py](../../../notifications/models.py), with `MAX_ATTEMPTS` and `MAX_AGE`.

Its `Kind` has `verify_email` and `member_left`. The remaining kinds are added with their preference switch, kept together in `notifications/models.py` as `PREFERENCE_FIELDS`:

| Value | Preference field | Step |
|---|---|---|
| `member_left` | `notify_member_left` | 4.2 (the kind exists since 4.1) |
| `invitation` | `notify_invitations` | 4.2 |
| `task_assigned` | `notify_assignments` | 4.2 |
| `rework` | `notify_rework` | 4.2 |
| `testing` | `notify_testing` | 4.2 |
| `comment` | `notify_comments` | 4.3 |

`verify_email` has no switch.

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
