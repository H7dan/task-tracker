from django.contrib import admin

from audit.admin import ReadOnlyAdmin

from .models import Task


@admin.register(Task)
class TaskAdmin(ReadOnlyAdmin):
    list_display = ("__str__", "project", "status", "priority", "assignee", "assigned_at")
    list_filter = ("status", "priority")
