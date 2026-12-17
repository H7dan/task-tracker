from django.conf import settings
from django.db import models


class Comment(models.Model):
    """A member's comment on a task; immutable in the MVP, created only by add_comment."""

    task = models.ForeignKey("tasks.Task", models.PROTECT, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")
    # The form enforces the length; add_comment allows an empty body only with attachments.
    body = models.TextField(max_length=10_000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        indexes = [models.Index(fields=["task", "created_at"])]

    def __str__(self):
        return f"Comment #{self.pk}"


class Attachment(models.Model):
    """Fields shared by comment and task attachments; the file itself is in object storage.

    Removal keeps the row with removed_at and removed_by, so the page can say a file was removed.
    """

    storage_key = models.CharField(max_length=255, unique=True)
    # Without its path; Django strips it and truncates the name to 255 characters on upload.
    original_filename = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=100)  # The type confirmed by validate_upload()
    size = models.PositiveIntegerField()  # Bytes
    uploaded_at = models.DateTimeField(auto_now_add=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=models.Q(removed_at__isnull=True, removed_by__isnull=True)
                | models.Q(removed_at__isnull=False, removed_by__isnull=False),
                name="%(class)s_removed_fields_match",
            ),
        ]

    def __str__(self):
        return self.original_filename

    @property
    def is_removed(self):
        return self.removed_at is not None


class CommentAttachment(Attachment):
    """A file of a comment, created only by add_comment."""

    kind = "comment"  # The <kind> part of the file URL

    comment = models.ForeignKey(Comment, models.PROTECT, related_name="attachments")

    class Meta(Attachment.Meta):
        ordering = ["pk"]  # Upload order

    @property
    def uploader(self):
        return self.comment.author


class TaskAttachment(Attachment):
    """A file attached directly to a task, created only by add_task_attachments."""

    kind = "task"  # The <kind> part of the file URL

    task = models.ForeignKey("tasks.Task", models.PROTECT, related_name="attachments")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")

    class Meta(Attachment.Meta):
        ordering = ["uploaded_at", "pk"]
        indexes = [models.Index(fields=["task", "uploaded_at"])]

    @property
    def uploader(self):
        return self.uploaded_by


class TaskSubscription(models.Model):
    """A member who follows a task's comments by email; created by follow_task and add_comment.

    Rows are deleted on unfollowing and when the membership ends (docs/data-model.md).
    """

    task = models.ForeignKey("tasks.Task", models.PROTECT, related_name="subscriptions")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="task_subscriptions"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Its index also serves lookups by task, so no separate one is needed.
        constraints = [
            models.UniqueConstraint(fields=["task", "user"], name="task_subscription_unique")
        ]

    def __str__(self):
        return f"{self.user} follows {self.task}"
