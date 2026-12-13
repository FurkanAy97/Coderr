from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from reviews_app.models import Review


class ReviewModelStrTests(APITestCase):
    """Tests for the review string representation."""

    def setUp(self):
        """Create a review."""
        user = User.objects.create_user(username="strbusiness")
        self.review = Review.objects.create(
            business_user=user,
            reviewer=user,
            rating=5,
            description="Great",
        )

    def test_review_str(self):
        """Review shows id and rating."""
        self.assertEqual(
            str(self.review), f"Review {self.review.pk} - 5 stars")
