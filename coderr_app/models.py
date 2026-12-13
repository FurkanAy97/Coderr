from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Offer(models.Model):
    """An offer published by a business user."""

    title = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="offers/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    user_details = models.ForeignKey(
        "profiles_app.UserProfile",
        on_delete=models.CASCADE,
        related_name="offers")

    class Meta:
        verbose_name = "Offer"
        verbose_name_plural = "Offers"
        ordering = ["-created_at"]

    def __str__(self):
        """Return the title and the owner's username."""
        return f"{self.title} by {self.user_details.user.username}"

    @property
    def min_price(self):
        """Return the lowest price among the offer's details."""
        return self.details.aggregate(value=models.Min("price"))["value"]

    @property
    def min_delivery_time(self):
        """Return the shortest delivery time among the details."""
        return self.details.aggregate(
            value=models.Min("delivery_time_in_days"))["value"]


class OfferDetail(models.Model):
    """A priced package (basic, standard, premium) of an offer."""

    OFFER_TYPE_CHOICES = [
        ("basic", "Basic"),
        ("standard", "Standard"),
        ("premium", "Premium"),
    ]

    offer = models.ForeignKey(
        Offer,
        on_delete=models.CASCADE,
        related_name="details")
    title = models.CharField(max_length=100)
    revisions = models.IntegerField(validators=[MinValueValidator(-1)])
    delivery_time_in_days = models.PositiveIntegerField(
        validators=[MinValueValidator(1)])
    price = models.DecimalField(max_digits=10, decimal_places=2)
    features = models.JSONField(default=list)
    offer_type = models.CharField(max_length=20, choices=OFFER_TYPE_CHOICES)

    class Meta:
        verbose_name = "Offer Detail"
        verbose_name_plural = "Offer Details"
        ordering = ["price"]

    def __str__(self):
        """Return the title and offer type."""
        return f"{self.title} ({self.offer_type})"


class Order(models.Model):
    """An order a customer placed for an offer detail."""

    OFFER_TYPE_CHOICES = [
        ("basic", "Basic"),
        ("standard", "Standard"),
        ("premium", "Premium"),
    ]
    STATUS_CHOISES = [
        ("in_progress", "In_Progress"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    customer_user = models.ForeignKey(
        "profiles_app.UserProfile",
        on_delete=models.CASCADE,
        related_name="customer_orders")
    business_user = models.ForeignKey(
        "profiles_app.UserProfile",
        on_delete=models.CASCADE,
        related_name="business_orders")
    title = models.CharField(max_length=100)
    revisions = models.IntegerField()
    delivery_time_in_days = models.IntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    features = models.JSONField(default=list)
    offer_type = models.CharField(max_length=20, choices=OFFER_TYPE_CHOICES)
    status = models.CharField(
        max_length=100,
        choices=STATUS_CHOISES,
        default="in_progress")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Order"
        verbose_name_plural = "Orders"
        ordering = ["-created_at"]

    def __str__(self):
        """Return the order id, title and status."""
        return f"Order {self.pk} - {self.title} ({self.status})"


class Review(models.Model):
    """A customer's rating and comment for a business user."""

    business_user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="business_reviews")
    reviewer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="reviews_made")
    rating = models.PositiveIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(5)])
    description = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Review"
        verbose_name_plural = "Reviews"
        ordering = ["-created_at"]

    def __str__(self):
        """Return the review id and rating."""
        return f"Review {self.pk} - {self.rating} stars"
