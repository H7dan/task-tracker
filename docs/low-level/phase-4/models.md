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

New application `notifications` (step 4.1), added to `PROJECT_APPS`, so its warnings are logged.

| Field | Type |
|---|---|
| `user` | `ForeignKey(User, on_delete=CASCADE, related_name="outgoing_emails")`; an outbox row is not a domain record and must not keep a user from being deleted |
| `kind` | `CharField(max_length=20, choices=Kind)` |
| `subject` | `CharField(max_length=255)` |
| `text_body` | `TextField()` |
| `html_body` | `TextField()` |
| `attempts` | `PositiveSmallIntegerField(default=0)` |
| `created_at` | `DateTimeField(auto_now_add=True)` |

Ordering: `created_at`, so the oldest emails are sent first. No extra index: the table holds only emails that are waiting.

`Kind` (`TextChoices`) and its preference switch, kept together in `notifications/models.py` as `PREFERENCE_FIELDS`:

| Value | Preference field | Recipient address |
|---|---|---|
| `verify_email` | — | Unverified email |
| `invitation` | `notify_invitations` | Verified email |
| `task_assigned` | `notify_assignments` | Verified email |
| `rework` | `notify_rework` | Verified email |
| `testing` | `notify_testing` | Verified email |
| `comment` | `notify_comments` | Verified email |
| `member_left` | `notify_member_left` | Verified email |

The constants `MAX_ATTEMPTS = 5` and `MAX_AGE = timedelta(days=3)` live in the same module.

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
