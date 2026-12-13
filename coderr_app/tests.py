from decimal import Decimal
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from coderr_app.api.serializers import ReviewSerializer
from coderr_app.models import Review
from offers_app.models import Offer
from orders_app.models import Order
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

    def test_review_str(self):
        """Review shows id and rating."""
        self.assertEqual(
            str(self.review), f"Review {self.review.pk} - 5 stars")
