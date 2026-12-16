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
