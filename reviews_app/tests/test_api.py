from django.contrib.auth.models import User
from django.urls import resolve, reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from profiles_app.models import UserProfile
from reviews_app.api.serializers import ReviewSerializer
from reviews_app.models import Review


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
        """A business user creating a review gets 403."""
        self.authenticate(self.business)
        payload = {
            "business_user": self.business.pk,
            "rating": 5,
            "description": "Great"}

        response = self.client.post(self.list_url, payload, format="json")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["detail"],
                         "Only customers can create reviews.")
        self.assertFalse(Review.objects.exists())

    def test_anonymous_cannot_create_review(self):
        """An anonymous user creating a review gets 401."""
        response = self.client.post(self.list_url, {
            "business_user": self.business.pk,
            "rating": 5,
            "description": "Great",
        }, format="json")

        self.assertEqual(response.status_code, 401)
        self.assertFalse(Review.objects.exists())

    def test_user_without_profile_cannot_create_review(self):
        """A user without a profile can read but cannot create reviews."""
        user = User.objects.create_user(username="no_profile")
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.list_url).status_code, 200)

        response = self.client.post(self.list_url, {}, format="json")

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Review.objects.exists())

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


class ReviewRouteCompatibilityTests(APITestCase):
    """Tests for review routes retained after splitting the routers."""

    ROUTES = (
        ("reviews-list", {}, "/api/reviews/"),
        ("reviews-detail", {"pk": 1}, "/api/reviews/1/"),
        ("reviews-list", {"format": "json"}, "/api/reviews.json"),
        ("reviews-detail", {"pk": 1, "format": "json"},
         "/api/reviews/1.json"),
    )

    def test_named_routes_and_format_suffixes(self):
        """Review routes keep their names and original URL formats."""
        for name, kwargs, expected in self.ROUTES:
            with self.subTest(name=name, kwargs=kwargs):
                self.assertEqual(reverse(name, kwargs=kwargs), expected)
                self.assertEqual(resolve(expected).url_name, name)
                self.assertEqual(self.client.get(expected).status_code, 401)

    def test_format_suffixed_api_root(self):
        """The API root preserves its suffixed links and response."""
        url = reverse("api-root", kwargs={"format": "json"})
        self.assertEqual(url, "/api/.json/")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            "offers": "http://testserver/api/offers.json",
            "orders": "http://testserver/api/orders.json",
            "reviews": "http://testserver/api/reviews.json",
        })
