from django.conf import settings
from django.db import models
from django.db.models import Q

# Domain records are never deleted, so foreign keys to them use PROTECT.


class Project(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    # Never changes, unlike owner.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="created_projects"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="owned_projects"
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    @property
    def is_closed(self):
        return self.closed_at is not None


class ProjectMembership(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active"
        REMOVED = "removed"

    project = models.ForeignKey(Project, models.PROTECT, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="project_memberships"
    )
    status = models.CharField(max_length=10, choices=Status)
    # The most recent activation; a removed member can be reactivated.
    activated_at = models.DateTimeField()
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            # A returning member reactivates the old row instead of getting a new one.
            models.UniqueConstraint(fields=["project", "user"], name="unique_project_member"),
            models.CheckConstraint(
                condition=Q(status="active", removed_at__isnull=True)
                | Q(status="removed", removed_at__isnull=False),
                name="membership_status_matches_removed_at",
            ),
        ]
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self):
        return f"{self.user} in {self.project}"


class MembershipRole(models.Model):
    class Role(models.TextChoices):
        PROJECT_ADMIN = "project_admin"
        MANAGER = "manager"
        TASK_CREATOR = "task_creator"
        DEVELOPER = "developer"
        TESTER = "tester"
        OBSERVER = "observer"

    # CASCADE: unlike domain records, role rows are deleted when a role is revoked.
    membership = models.ForeignKey(ProjectMembership, models.CASCADE, related_name="roles")
    role = models.CharField(max_length=20, choices=Role)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["membership", "role"], name="unique_membership_role")
        ]

    def __str__(self):
        return self.role
