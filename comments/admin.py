from django.contrib import admin

from audit.admin import ReadOnlyAdmin

from .models import Comment, CommentAttachment, TaskAttachment


@admin.register(Comment)
class CommentAdmin(ReadOnlyAdmin):
    list_display = ("__str__", "task", "author", "created_at")


@admin.register(CommentAttachment)
class CommentAttachmentAdmin(ReadOnlyAdmin):
    list_display = (
        "original_filename",
        "comment",
        "mime_type",
        "size",
        "uploaded_at",
        "removed_at",
    )


@admin.register(TaskAttachment)
class TaskAttachmentAdmin(ReadOnlyAdmin):
    list_display = (
        "original_filename",
        "task",
        "uploaded_by",
        "mime_type",
        "size",
        "uploaded_at",
        "removed_at",
    )
