from decimal import Decimal

from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from orders_app.models import Order
from profiles_app.models import UserProfile


class OrderModelStrTests(APITestCase):
    """Tests for the order string representation."""

    def setUp(self):
        """Create a user profile and an order."""
        user = User.objects.create_user(username="strbusiness")
        profile = UserProfile.objects.create(user=user, user_type="business")
        self.order = Order.objects.create(
            customer_user=profile,
            business_user=profile,
            title="Order title",
            revisions=1,
            delivery_time_in_days=2,
            price=Decimal("10.00"),
            offer_type="basic",
        )

    def test_order_str(self):
        """Order shows id, title and status."""
        self.assertEqual(
            str(self.order), f"Order {self.order.pk} - Order title "
            "(in_progress)")
