from django.contrib import admin

from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    """Admin configuration for user profiles."""

    list_display = ("user", "user_type", "first_name", "last_name")
    list_filter = ("user_type",)
    search_fields = (
        "user__username",
        "user__email",
        "first_name",
        "last_name")
