from django.contrib import admin

from .models import Offer, OfferDetail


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
