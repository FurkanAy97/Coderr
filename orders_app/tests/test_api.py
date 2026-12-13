from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import resolve, reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from offers_app.models import Offer, OfferDetail
from orders_app.models import Order
from profiles_app.models import UserProfile


class OrderCreateTests(APITestCase):
    """Tests for creating orders."""

    def setUp(self):
        """Create a customer, a business user and an offer detail."""
        self.customer = User.objects.create_user(username="order_customer")
        self.customer_profile = UserProfile.objects.create(
            user=self.customer, user_type="customer")
        self.business = User.objects.create_user(username="order_business")
        business_profile = UserProfile.objects.create(
            user=self.business, user_type="business")
        offer = Offer.objects.create(
            title="Offer title",
            user_details=business_profile)
        self.detail = OfferDetail.objects.create(
            offer=offer,
            title="Basic package",
            revisions=-1,
            delivery_time_in_days=5,
            price=Decimal("125.50"),
            features=["Logo"],
            offer_type="basic",
        )
        self.url = reverse("orders-list")

    def authenticate(self, user):
        """Authenticate the client with a token for the user."""
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_customer_creates_order_from_offer_detail(self):
        """A customer gets an order copied from the offer detail."""
        self.authenticate(self.customer)
        response = self.client.post(
            self.url, {
                "offer_detail_id": self.detail.pk}, format="json")

        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(order.customer_user, self.customer_profile)
        self.assertEqual(order.business_user.user, self.business)
        self.assertEqual(order.title, "Basic package")
        self.assertEqual(order.revisions, -1)
        self.assertEqual(order.delivery_time_in_days, 5)
        self.assertEqual(order.price, Decimal("125.50"))
        self.assertEqual(order.features, ["Logo"])
        self.assertEqual(order.offer_type, "basic")
        self.assertEqual(order.status, "in_progress")
        self.assertEqual(response.data["customer_user"], self.customer.pk)
        self.assertEqual(response.data["business_user"], self.business.pk)

    def test_invalid_and_missing_detail_ids(self):
        """Bad ids return 400 and unknown ids return 404."""
        self.authenticate(self.customer)
        for payload, expected_status in [
                ({}, 400),
                ({"offer_detail_id": "abc"}, 400),
                ({"offer_detail_id": 0}, 400),
                ({"offer_detail_id": 999999}, 404),
        ]:
            with self.subTest(payload=payload):
                response = self.client.post(self.url, payload, format="json")
                self.assertEqual(response.status_code, expected_status)
        self.assertFalse(Order.objects.exists())

    def test_only_authenticated_customers_can_create_orders(self):
        """Anonymous gets 401 and business users get 403."""
        payload = {"offer_detail_id": self.detail.pk}
        self.assertEqual(
            self.client.post(
                self.url,
                payload,
                format="json").status_code,
            401)
        self.authenticate(self.business)
        self.assertEqual(
            self.client.post(
                self.url,
                payload,
                format="json").status_code,
            403)
        self.assertFalse(Order.objects.exists())


class OrderUpdateTests(APITestCase):
    """Tests for updating orders."""

    def setUp(self):
        """Create an order with customer, business and other user."""
        self.customer = User.objects.create_user(username="order_customer")
        customer_profile = UserProfile.objects.create(
            user=self.customer, user_type="customer")
        self.business = User.objects.create_user(username="order_business")
        business_profile = UserProfile.objects.create(
            user=self.business, user_type="business")
        self.other_user = User.objects.create_user(username="other_customer")
        UserProfile.objects.create(user=self.other_user, user_type="customer")
        self.order = Order.objects.create(
            customer_user=customer_profile,
            business_user=business_profile,
            title="Basic package",
            revisions=2,
            delivery_time_in_days=5,
            price=Decimal("125.50"),
            features=["Logo"],
            offer_type="basic",
        )
        self.url = reverse("orders-detail", kwargs={"pk": self.order.pk})

    def test_business_user_updates_status_only(self):
        """The business user changes only the status."""
        self.client.force_authenticate(user=self.business)
        response = self.client.patch(
            self.url, {
                "status": "completed", "title": "Changed"}, format="json")

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "completed")
        self.assertEqual(self.order.title, "Basic package")

    def test_customer_cannot_update_order(self):
        """The customer gets 403 when updating an order."""
        self.client.force_authenticate(user=self.customer)
        response = self.client.patch(
            self.url, {"status": "completed"}, format="json")

        self.assertEqual(response.status_code, 403)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "in_progress")

    def test_missing_or_unrelated_order_returns_404(self):
        """Unknown or unrelated orders return 404."""
        self.client.force_authenticate(user=self.other_user)
        for url in [
                self.url,
                reverse("orders-detail", kwargs={"pk": self.order.pk + 1}),
        ]:
            with self.subTest(url=url):
                response = self.client.patch(
                    url, {"status": "completed"}, format="json")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(
                    str(response.data["detail"]),
                    "No Order matches the given query.")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "in_progress")

    def test_business_user_cannot_set_invalid_status(self):
        """An invalid status value returns 400."""
        self.client.force_authenticate(user=self.business)
        response = self.client.patch(
            self.url, {"status": "invalid"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("status", response.data)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "in_progress")


class OrderCountViewTests(APITestCase):
    """Tests for the in-progress order count endpoint."""

    def setUp(self):
        """Create customer and two business users."""
        self.customer = User.objects.create_user(username="count_customer")
        self.customer_profile = UserProfile.objects.create(
            user=self.customer, user_type="customer")
        self.business = User.objects.create_user(username="count_business")
        self.business_profile = UserProfile.objects.create(
            user=self.business, user_type="business")
        self.other_business = User.objects.create_user(
            username="other_business")
        self.other_profile = UserProfile.objects.create(
            user=self.other_business, user_type="business")
        self.url = reverse("order-count", kwargs={"pk": self.business.pk})

    def create_order(self, business_profile, order_status):
        """Create an order with the given status."""
        return Order.objects.create(
            customer_user=self.customer_profile,
            business_user=business_profile,
            title="Basic package",
            revisions=2,
            delivery_time_in_days=5,
            price=Decimal("125.50"),
            features=["Logo"],
            offer_type="basic",
            status=order_status,
        )

    def test_requires_authentication(self):
        """The count endpoint returns 401 without a token."""
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_counts_only_in_progress_orders_for_business_user(self):
        """Only in-progress orders of that business user are counted."""
        self.client.force_authenticate(user=self.customer)
        self.create_order(self.business_profile, "in_progress")
        self.create_order(self.business_profile, "in_progress")
        self.create_order(self.business_profile, "completed")
        self.create_order(self.business_profile, "cancelled")
        self.create_order(self.other_profile, "in_progress")

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"order_count": 2})

    def test_business_without_in_progress_orders_returns_zero(self):
        """A business without in-progress orders has a count of 0."""
        self.client.force_authenticate(user=self.customer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"order_count": 0})

        self.create_order(self.business_profile, "completed")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"order_count": 0})

    def test_non_business_or_missing_user_returns_404(self):
        """Customers and unknown ids return 404."""
        self.client.force_authenticate(user=self.customer)
        no_profile = User.objects.create_user(username="no_profile")
        for user_id in (self.customer.pk, no_profile.pk, no_profile.pk + 100):
            with self.subTest(user_id=user_id):
                response = self.client.get(
                    reverse("order-count", kwargs={"pk": user_id}))
                self.assertEqual(response.status_code, 404)

    @override_settings(DEBUG=False)
    def test_unexpected_error_returns_500(self):
        """An unexpected database error returns 500."""
        self.client.force_authenticate(user=self.customer)
        self.client.raise_request_exception = False
        with patch(
            "orders_app.api.views.Order.objects.filter",
            side_effect=RuntimeError("database failure"),
        ):
            with self.assertLogs("django.request", level="ERROR"):
                response = self.client.get(self.url)
        self.assertEqual(response.status_code, 500)


class CompletedOrderCountViewTests(APITestCase):
    """Tests for the completed order count endpoint."""

    def setUp(self):
        """Create a customer and a business user."""
        self.customer = User.objects.create_user(username="done_customer")
        self.customer_profile = UserProfile.objects.create(
            user=self.customer, user_type="customer")
        self.business = User.objects.create_user(username="done_business")
        self.business_profile = UserProfile.objects.create(
            user=self.business, user_type="business")
        self.url = reverse(
            "completed-order-count", kwargs={"pk": self.business.pk})

    def create_order(self, order_status):
        """Create an order for the business with the given status."""
        return Order.objects.create(
            customer_user=self.customer_profile,
            business_user=self.business_profile,
            title="Basic package",
            revisions=2,
            delivery_time_in_days=5,
            price=Decimal("10.00"),
            offer_type="basic",
            status=order_status,
        )

    def test_requires_authentication(self):
        """Without a token the endpoint returns 401."""
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_counts_only_completed_orders(self):
        """Only completed orders are counted."""
        self.client.force_authenticate(user=self.customer)
        self.create_order("completed")
        self.create_order("completed")
        self.create_order("in_progress")

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"completed_order_count": 2})

    def test_unknown_business_returns_404(self):
        """A non-business user id returns 404."""
        self.client.force_authenticate(user=self.customer)
        url = reverse(
            "completed-order-count", kwargs={"pk": self.customer.pk})

        self.assertEqual(self.client.get(url).status_code, 404)


class OrderRouteCompatibilityTests(APITestCase):
    """Tests for order routes retained after splitting the routers."""

    ROUTES = (
        ("orders-list", {}, "/api/orders/"),
        ("orders-detail", {"pk": 1}, "/api/orders/1/"),
        ("orders-list", {"format": "json"}, "/api/orders.json"),
        ("orders-detail", {"pk": 1, "format": "json"},
         "/api/orders/1.json"),
        ("order-count", {"pk": 1}, "/api/order-count/1/"),
        ("completed-order-count", {"pk": 1},
         "/api/completed-order-count/1/"),
    )

    def test_api_root_retains_order_link(self):
        """The API root continues to list the order endpoint."""
        response = self.client.get(reverse("api-root"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["orders"], "http://testserver/api/orders/")

    def test_named_routes_and_format_suffixes(self):
        """Order routes keep their names and original URL formats."""
        for name, kwargs, expected in self.ROUTES:
            with self.subTest(name=name, kwargs=kwargs):
                self.assertEqual(reverse(name, kwargs=kwargs), expected)
                self.assertEqual(resolve(expected).url_name, name)
                self.assertEqual(self.client.get(expected).status_code, 401)
