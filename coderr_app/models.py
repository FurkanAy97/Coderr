from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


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
