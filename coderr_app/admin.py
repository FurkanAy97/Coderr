from django.contrib import admin

from .models import Offer, OfferDetail, Order, Review, UserProfile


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


class OfferDetailInline(admin.TabularInline):
    """Inline editor for the details of an offer."""

    model = OfferDetail
    extra = 0


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    """Admin configuration for offers."""

    list_display = ("title", "user_details", "created_at", "updated_at")
    search_fields = ("title", "description", "user_details__user__username")
    inlines = [OfferDetailInline]


@admin.register(OfferDetail)
class OfferDetailAdmin(admin.ModelAdmin):
    """Admin configuration for offer details."""

    list_display = (
        "title",
        "offer",
        "offer_type",
        "price",
        "delivery_time_in_days")
    list_filter = ("offer_type",)
    search_fields = ("title", "offer__title")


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
