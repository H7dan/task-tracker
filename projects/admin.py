from django.contrib import admin

from audit.admin import ReadOnlyAdmin

from .models import MembershipRole, Project, ProjectMembership


@admin.register(Project)
class ProjectAdmin(ReadOnlyAdmin):
    list_display = ("name", "owner", "closed_at", "created_at")
    search_fields = ("name",)


class MembershipRoleInline(admin.TabularInline):
    model = MembershipRole
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ProjectMembership)
class ProjectMembershipAdmin(ReadOnlyAdmin):
    list_display = ("project", "user", "status", "activated_at")
    list_filter = ("status",)
    inlines = [MembershipRoleInline]
