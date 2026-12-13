from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from coderr_app.api.serializers import ReviewSerializer
from coderr_app.models import Order, Review
from offers_app.models import Offer, OfferDetail
from profiles_app.models import UserProfile


class ReviewSerializerTests(APITestCase):
    """Tests for ReviewSerializer validation."""

    def setUp(self):
        """Create reviewer, business, customer and profile-less users."""
        self.reviewer = User.objects.create_user(username="reviewer")
        self.business = User.objects.create_user(username="review_business")
        UserProfile.objects.create(user=self.business, user_type="business")
        self.customer = User.objects.create_user(username="review_customer")
        UserProfile.objects.create(user=self.customer, user_type="customer")
        self.no_profile = User.objects.create_user(
            username="review_no_profile")

    def serializer_for(self, user):
        """Build a review serializer targeting the given user."""
        return ReviewSerializer(data={
            "business_user": user.pk,
            "reviewer": self.reviewer.pk,
            "rating": 5,
            "description": "Great work",
        })

    def test_accepts_business_user(self):
        """A business user is a valid review target."""
        serializer = self.serializer_for(self.business)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.save(
                reviewer=self.reviewer).business_user,
            self.business)

    def test_rejects_customer_and_user_without_profile(self):
        """Customers and profile-less users are rejected as targets."""
        for user in (self.customer, self.no_profile):
            with self.subTest(user=user):
                serializer = self.serializer_for(user)
                self.assertFalse(serializer.is_valid())
                self.assertEqual(
                    str(serializer.errors["business_user"][0]),
                    "only business users are allowed.",
                )


class ReviewPermissionTests(APITestCase):
    """Tests for IsReviewerOrReadOnly on review detail."""

    def setUp(self):
        """Create a review written by one user."""
        self.reviewer = User.objects.create_user(username="nora")
        self.other = User.objects.create_user(username="max")
        self.business = User.objects.create_user(username="reviewed_business")
        UserProfile.objects.create(user=self.business, user_type="business")
        self.review = Review.objects.create(
            business_user=self.business,
            reviewer=self.reviewer,
            rating=4,
            description="Good",
        )
        self.url = reverse("reviews-detail", kwargs={"pk": self.review.pk})

    def test_only_reviewer_can_update_or_delete(self):
        """Another user gets 403 on patch and delete."""
        self.client.force_authenticate(user=self.other)
        self.assertEqual(
            self.client.patch(
                self.url, {
                    "rating": 9}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(self.url).status_code, 403)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 4)

    def test_reviewer_can_update_and_delete(self):
        """The reviewer can patch and delete the review."""
        self.client.force_authenticate(user=self.reviewer)
        response = self.client.patch(self.url, {"rating": 5}, format="json")
        self.assertEqual(response.status_code, 200)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 5)
        self.assertEqual(self.client.delete(self.url).status_code, 204)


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
            "coderr_app.api.views.Order.objects.filter",
            side_effect=RuntimeError("database failure"),
        ):
            with self.assertLogs("django.request", level="ERROR"):
                response = self.client.get(self.url)
        self.assertEqual(response.status_code, 500)


class ReviewEndpointTests(APITestCase):
    """Tests for the review endpoints."""

    def setUp(self):
        """Create a business user, two customers and their tokens."""
        self.business = User.objects.create_user(username="rev_business")
        self.business_profile = UserProfile.objects.create(
            user=self.business, user_type="business")
        self.customer = User.objects.create_user(username="rev_customer")
        UserProfile.objects.create(user=self.customer, user_type="customer")
        self.other_customer = User.objects.create_user(
            username="rev_other_customer")
        UserProfile.objects.create(
            user=self.other_customer,
            user_type="customer")
        self.tokens = {
            user: Token.objects.create(user=user)
            for user in (self.business, self.customer, self.other_customer)
        }
        self.list_url = reverse("reviews-list")

    def authenticate(self, user):
        """Authenticate the client with the user's token."""
        key = self.tokens[user].key
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {key}")

    def create_review(self, reviewer, business=None, rating=4):
        """Create a review for the business user."""
        return Review.objects.create(
            business_user=business or self.business,
            reviewer=reviewer,
            rating=rating,
            description="Solid work",
        )

    def detail_url(self, review):
        """Return the detail url of the review."""
        return reverse("reviews-detail", kwargs={"pk": review.pk})

    def test_list_returns_200_for_authenticated_user(self):
        """An authenticated user can list reviews."""
        self.authenticate(self.customer)
        self.assertEqual(self.client.get(self.list_url).status_code, 200)

    def test_list_returns_401_without_token(self):
        """Listing reviews without a token returns 401."""
        self.assertEqual(self.client.get(self.list_url).status_code, 401)

    def test_list_filters_by_business_user_id(self):
        """business_user_id limits the list to that business."""
        other_business = User.objects.create_user(
            username="rev_other_business")
        UserProfile.objects.create(user=other_business, user_type="business")
        wanted = self.create_review(self.customer)
        self.create_review(self.customer, business=other_business)
        self.authenticate(self.customer)

        response = self.client.get(
            self.list_url, {
                "business_user_id": self.business.pk})

        self.assertEqual([review["id"]
                         for review in response.data], [wanted.pk])

    def test_customer_creates_review_with_201(self):
        """A customer creating a review gets 201."""
        self.authenticate(self.customer)
        payload = {
            "business_user": self.business.pk,
            "rating": 5,
            "description": "Great"}

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 201)

    def test_created_review_uses_logged_in_user_as_reviewer(self):
        """The reviewer is the logged-in user."""
        self.authenticate(self.customer)
        payload = {
            "business_user": self.business.pk,
            "rating": 5,
            "description": "Great"}

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.data["reviewer"], self.customer.pk)

    def test_business_user_cannot_create_review(self):
        """A business user creating a review gets 401."""
        self.authenticate(self.business)
        payload = {
            "business_user": self.business.pk,
            "rating": 5,
            "description": "Great"}

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 401)

    def test_duplicate_review_returns_403(self):
        """A second review of the same business returns 403."""
        self.create_review(self.customer)
        self.authenticate(self.customer)
        payload = {
            "business_user": self.business.pk,
            "rating": 3,
            "description": "Again"}

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 403)

    def test_creator_updates_rating_with_200(self):
        """The creator can change the rating."""
        review = self.create_review(self.customer)
        self.authenticate(self.customer)

        response = self.client.patch(
            self.detail_url(review), {
                "rating": 2}, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["rating"], 2)

    def test_other_user_cannot_update_review(self):
        """Another user patching a review gets 403."""
        review = self.create_review(self.customer)
        self.authenticate(self.other_customer)

        response = self.client.patch(
            self.detail_url(review), {
                "rating": 1}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_business_user_cannot_be_changed(self):
        """Patching business_user returns 400."""
        review = self.create_review(self.customer)
        other_business = User.objects.create_user(username="rev_new_business")
        UserProfile.objects.create(user=other_business, user_type="business")
        self.authenticate(self.customer)

        response = self.client.patch(
            self.detail_url(review), {
                "business_user": other_business.pk}, format="json")

        self.assertEqual(response.status_code, 400)

    def test_creator_deletes_review_with_204(self):
        """The creator can delete the review."""
        review = self.create_review(self.customer)
        self.authenticate(self.customer)

        self.assertEqual(
            self.client.delete(
                self.detail_url(review)).status_code,
            204)

    def test_other_user_cannot_delete_review(self):
        """Another user deleting a review gets 403."""
        review = self.create_review(self.customer)
        self.authenticate(self.other_customer)

        self.assertEqual(
            self.client.delete(
                self.detail_url(review)).status_code,
            403)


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


class ModelStrTests(APITestCase):
    """Tests for the __str__ methods of all models."""

    def setUp(self):
        """Create one object of every model."""
        self.user = User.objects.create_user(username="strbusiness")
        self.profile = UserProfile.objects.create(
            user=self.user, user_type="business")
        self.order = Order.objects.create(
            customer_user=self.profile,
            business_user=self.profile,
            title="Order title",
            revisions=1,
            delivery_time_in_days=2,
            price=Decimal("10.00"),
            offer_type="basic",
        )
        self.review = Review.objects.create(
            business_user=self.user,
            reviewer=self.user,
            rating=5,
            description="Great",
        )

    def test_order_str(self):
        """Order shows id, title and status."""
        self.assertEqual(
            str(self.order), f"Order {self.order.pk} - Order title "
            "(in_progress)")

    def test_review_str(self):
        """Review shows id and rating."""
        self.assertEqual(
            str(self.review), f"Review {self.review.pk} - 5 stars")
