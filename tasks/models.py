from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from projects.models import Project


class Task(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        TODO = "todo", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        READY_FOR_TESTING = "ready_for_testing", "Ready for testing"
        TESTING = "testing", "Testing in progress"
        REWORK = "rework", "Rework"
        PRODUCTION = "production", "Production"
        CLOSED = "closed", "Closed"

    class Priority(models.TextChoices):
        LOW = "low"
        MEDIUM = "medium"
        HIGH = "high"
        CRITICAL = "critical"

    ACTIVE_STATUSES = {
        Status.DRAFT,
        Status.TODO,
        Status.IN_PROGRESS,
        Status.READY_FOR_TESTING,
        Status.TESTING,
        Status.REWORK,
    }
    DEVELOPMENT_STATUSES = {Status.TODO, Status.IN_PROGRESS, Status.REWORK}
    TESTING_STATUSES = {Status.READY_FOR_TESTING, Status.TESTING}
    COMPLETED_STATUSES = {Status.PRODUCTION, Status.CLOSED}
    # The pool an unassigned task waits in, by status (docs/roles-and-workflow.md).
    # Pool keys double as the task list filter keys.
    STATUS_POOLS = {
        Status.DRAFT: "draft_pool",
        Status.TODO: "development_pool",
        Status.REWORK: "development_pool",
        Status.READY_FOR_TESTING: "testing_pool",
    }
    POOL_NAMES = {
        "draft_pool": "Draft pool",
        "development_pool": "Development pool",
        "testing_pool": "Testing pool",
    }

    project = models.ForeignKey(Project, models.PROTECT, related_name="tasks")
    # Titles are optional: a task without one is shown as display_name.
    title = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status, default=Status.DRAFT)
    priority = models.CharField(max_length=10, choices=Priority, default=Priority.MEDIUM)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="created_tasks"
    )
    # Who acts next; empty means the task waits in the pool of its status.
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        models.PROTECT,
        null=True,
        blank=True,
        related_name="assigned_tasks",
    )
    developer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        models.PROTECT,
        null=True,
        blank=True,
        related_name="developed_tasks",
    )
    tester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        models.PROTECT,
        null=True,
        blank=True,
        related_name="tested_tasks",
    )
    due_date = models.DateField(null=True, blank=True)
    # When assignee last changed, including entering a pool; lists are sorted by it.
    assigned_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-assigned_at"]
        constraints = [
            # Only relations between columns; roles and memberships are checked in services.
            # Each assignee=F(...) branch also requires both columns to be non-null:
            # in SQL NULL = x is unknown, and a CHECK constraint accepts unknown.
            models.CheckConstraint(
                name="task_participants_match_status",
                condition=(
                    Q(status="draft", developer__isnull=True, tester__isnull=True)
                    | Q(
                        status__in=["todo", "rework"],
                        assignee__isnull=False,
                        developer__isnull=False,
                        assignee=F("developer"),
                    )
                    | Q(
                        status__in=["todo", "rework"],
                        assignee__isnull=True,
                        developer__isnull=True,
                    )
                    | Q(
                        status="in_progress",
                        assignee__isnull=False,
                        developer__isnull=False,
                        assignee=F("developer"),
                    )
                    | Q(
                        status="ready_for_testing",
                        assignee__isnull=False,
                        tester__isnull=False,
                        assignee=F("tester"),
                    )
                    | Q(status="ready_for_testing", assignee__isnull=True, tester__isnull=True)
                    | Q(
                        status="testing",
                        assignee__isnull=False,
                        tester__isnull=False,
                        assignee=F("tester"),
                    )
                    | Q(status__in=["production", "closed"], assignee__isnull=True)
                ),
            ),
        ]
        indexes = [
            models.Index(fields=["project", "status"]),
            models.Index(fields=["assignee", "status"]),
            models.Index(fields=["developer", "status"]),
            models.Index(fields=["tester", "status"]),
        ]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return self.title or f"Task #{self.pk}"

    @property
    def pool_name(self):
        """The pool the task waits in; None when it has an assignee or its status has no pool."""
        pool = self.STATUS_POOLS.get(self.status)
        return self.POOL_NAMES[pool] if pool and self.assignee_id is None else None
