from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class AccountUserAdmin(UserAdmin):
    list_display = ("username", "account_code", "email", "is_staff")
    search_fields = ("username", "account_code", "email")
    # Email changes only through the profile, which verifies the new address again.
    readonly_fields = ("account_code", "email", "email_verified_at")
    fieldsets = (
        *UserAdmin.fieldsets,
        ("Account", {"fields": ("account_code", "email_verified_at")}),
    )
