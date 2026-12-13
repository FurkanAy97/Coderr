from django.contrib import admin

from .models import Order, Review


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Admin configuration for orders."""

    list_display = (
        "title",
        "customer_user",
        "business_user",
        "status",
        "created_at")
    list_filter = ("status", "offer_type")
    search_fields = (
        "title",
        "customer_user__user__username",
        "business_user__user__username")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    """Admin configuration for reviews."""

    list_display = ("business_user", "reviewer", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = (
        "business_user__username",
        "reviewer__username",
        "description")
