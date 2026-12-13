from decimal import Decimal

from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from offers_app.models import Offer, OfferDetail
from profiles_app.models import UserProfile


class OfferModelStrTests(APITestCase):
    """Tests for the offer and offer detail string representations."""

    def setUp(self):
        """Create a business profile, offer and detail."""
        user = User.objects.create_user(username="strbusiness")
        profile = UserProfile.objects.create(user=user, user_type="business")
        self.offer = Offer.objects.create(title="Logo", user_details=profile)
        self.detail = OfferDetail.objects.create(
            offer=self.offer,
            title="Basic",
            revisions=1,
            delivery_time_in_days=2,
            price=Decimal("10.00"),
            offer_type="basic",
        )

    def test_offer_str(self):
        """Offer shows title and owner."""
        self.assertEqual(str(self.offer), "Logo by strbusiness")

    def test_offer_detail_str(self):
        """OfferDetail shows title and offer type."""
        self.assertEqual(str(self.detail), "Basic (basic)")
