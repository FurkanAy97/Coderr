from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase

from offers_app.models import Offer
from profiles_app.models import UserProfile
from reviews_app.models import Review


class BaseInfoViewTests(APITestCase):
    """Tests for the public base-info endpoint."""

    def setUp(self):
        """Create a business user and two customers."""
        self.business = User.objects.create_user(username="info_business")
        self.business_profile = UserProfile.objects.create(
            user=self.business, user_type="business")
        self.customer = User.objects.create_user(username="info_customer")
        UserProfile.objects.create(user=self.customer, user_type="customer")
        self.other_customer = User.objects.create_user(
            username="info_other_customer")
        UserProfile.objects.create(
            user=self.other_customer,
            user_type="customer")
        self.url = reverse("base-info")

    def test_returns_200_without_token(self):
        """base-info is public."""
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_returns_counts_and_rounded_average(self):
        """Counts are correct and the average has one decimal."""
        for reviewer, rating in ((self.customer, 5), (self.other_customer, 4)):
            Review.objects.create(
                business_user=self.business,
                reviewer=reviewer,
                rating=rating,
                description="ok")
        third = User.objects.create_user(username="info_third_customer")
        Review.objects.create(
            business_user=self.business,
            reviewer=third,
            rating=4,
            description="ok")
        Offer.objects.create(title="Offer", user_details=self.business_profile)

        response = self.client.get(self.url)

        self.assertEqual(
            response.data,
            {
                "review_count": 3,
                "average_rating": 4.3,
                "business_profile_count": 1,
                "offer_count": 1,
            },
        )

    def test_average_rating_is_zero_without_reviews(self):
        """Without reviews the average rating is 0."""
        self.assertEqual(self.client.get(self.url).data["average_rating"], 0)
