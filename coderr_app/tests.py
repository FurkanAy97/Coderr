from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from coderr_app.api.serializers import OfferSerializer, ReviewSerializer
from coderr_app.models import Offer, OfferDetail, Order, Review, UserProfile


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


class OfferSerializerTests(APITestCase):
    """Tests for OfferSerializer."""

    def setUp(self):
        """Create a business user with a profile."""
        self.user = User.objects.create_user(
            username="designer",
            email="designer@example.com",
            password="test-password",
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            user_type="business",
            first_name="Dana",
            last_name="Designer",
        )

    def test_creates_offer_with_three_details_and_calculated_minimums(self):
        """Three details are saved and minimums are calculated."""
        payload = {
            "title": "Design-Paket",
            "image": None,
            "description": "Drei Design-Stufen",
            "details": [
                {
                    "title": "Basic",
                    "revisions": 2,
                    "delivery_time_in_days": 5,
                    "price": "100.00",
                    "features": ["Logo"],
                    "offer_type": "basic",
                },
                {
                    "title": "Standard",
                    "revisions": 5,
                    "delivery_time_in_days": 7,
                    "price": "200.00",
                    "features": ["Logo", "Briefpapier"],
                    "offer_type": "standard",
                },
                {
                    "title": "Premium",
                    "revisions": 10,
                    "delivery_time_in_days": 10,
                    "price": "500.00",
                    "features": ["Logo", "Flyer"],
                    "offer_type": "premium",
                },
            ],
        }

        serializer = OfferSerializer(data=payload)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        offer = serializer.save(user_details=self.profile)

        self.assertEqual(offer.details.count(), 3)
        self.assertEqual(offer.min_price, Decimal("100.00"))
        self.assertEqual(offer.min_delivery_time, 5)
        self.assertEqual(serializer.data["user"], self.user.pk)
        self.assertEqual(
            serializer.data["user_details"]["username"],
            "designer")

    def test_rejects_offer_with_other_than_three_details(self):
        """An offer without exactly three details is invalid."""
        serializer = OfferSerializer(
            data={"title": "Unvollständiges Paket", "details": []}
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("details", serializer.errors)


class OfferListViewSetTests(APITestCase):
    """Tests for the offer and offer detail endpoints."""

    def setUp(self):
        """Create a business user with two offers."""
        self.user = User.objects.create_user(
            username="business_owner",
            email="owner@example.com",
            password="test-password",
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            user_type="business",
        )
        self.cheaper_offer = self.create_offer(
            "Logo Design",
            [("basic", 100, 5), ("standard", 200, 7), ("premium", 500, 10)],
        )
        self.expensive_offer = self.create_offer(
            "Website Design",
            [("basic", 250, 4), ("standard", 400, 8), ("premium", 800, 12)],
        )
        self.url = reverse("offers-list")

    def create_offer(self, title, detail_values):
        """Create an offer with details from (type, price, days) tuples."""
        offer = Offer.objects.create(
            title=title,
            description=f"Beschreibung für {title}",
            user_details=self.profile,
        )
        OfferDetail.objects.bulk_create(
            [
                OfferDetail(
                    offer=offer,
                    title=offer_type.title(),
                    revisions=2,
                    delivery_time_in_days=delivery_time,
                    price=price,
                    features=["Design"],
                    offer_type=offer_type,
                )
                for offer_type, price, delivery_time in detail_values
            ]
        )
        return offer

    def test_returns_paginated_offers_with_calculated_values(self):
        """The list is paginated and includes calculated minimums."""
        response = self.client.get(self.url, {"page_size": 1})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertIsNotNone(response.data["next"])
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["title"],
            "Website Design")
        self.assertEqual(response.data["results"][0]["min_price"], 250)
        self.assertEqual(response.data["results"][0]["min_delivery_time"], 4)

    def test_offer_list_and_detail_contain_detail_links(self):
        """List and detail show details as id and url only."""
        list_response = self.client.get(self.url)
        detail_url = reverse("offers-detail",
                             kwargs={"pk": self.expensive_offer.pk})
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        detail_response = self.client.get(detail_url)

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(detail_response.status_code, 200)
        list_offer = next(
            offer for offer in list_response.data["results"]
            if offer["id"] == self.expensive_offer.pk
        )
        expected = {
            detail.pk: f"/offerdetails/{detail.pk}/"
            for detail in self.expensive_offer.details.all()
        }
        for details in [
                list_offer["details"],
                detail_response.data["details"]]:
            self.assertTrue(
                all(set(detail) == {"id", "url"} for detail in details))
            self.assertEqual({detail["id"]: detail["url"]
                             for detail in details}, expected)

    def test_filters_by_minimum_price_and_search_text(self):
        """min_price and search narrow down the list."""
        response = self.client.get(
            self.url,
            {"min_price": "200", "search": "website"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["title"],
            "Website Design")

    def test_orders_by_public_min_price_parameter(self):
        """ordering=min_price sorts by the lowest price."""
        response = self.client.get(self.url, {"ordering": "min_price"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["title"], "Logo Design")

    def test_rejects_invalid_query_parameters(self):
        """Invalid creator_id and page_size return 400."""
        response = self.client.get(self.url, {"creator_id": "abc"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("creator_id", response.data)

        response = self.client.get(self.url, {"page_size": "not-a-number"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("page_size", response.data)

    def test_post_requires_authentication(self):
        """Creating an offer without a token returns 401."""
        response = self.client.post(
            self.url, self.offer_payload(), format="json")
        self.assertEqual(response.status_code, 401)

    def test_customer_cannot_create_offer(self):
        """A customer creating an offer gets 403."""
        customer = User.objects.create_user(
            username="customer_user",
            email="customer@example.com",
            password="test-password",
        )
        UserProfile.objects.create(user=customer, user_type="customer")
        token = Token.objects.create(user=customer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            self.url, self.offer_payload(), format="json")
        self.assertEqual(response.status_code, 403)

    def test_business_user_can_create_offer_with_three_details(self):
        """A business user creates an offer with three details."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            self.url, self.offer_payload(), format="json")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["user"], self.user.pk)
        self.assertEqual(len(response.data["details"]), 3)
        self.assertEqual(Offer.objects.count(), 3)

    def test_business_user_cannot_create_duplicate_offer_title(self):
        """A second offer with the same title returns 400."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        payload = self.offer_payload()

        first_response = self.client.post(self.url, payload, format="json")
        second_response = self.client.post(self.url, payload, format="json")

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 400)
        self.assertIn("title", second_response.data)
        self.assertEqual(Offer.objects.count(), 3)

    def test_offer_detail_get_requires_authentication(self):
        """Offer detail view returns 401 without and 200 with a token."""
        url = reverse("offers-detail", kwargs={"pk": self.expensive_offer.pk})

        self.assertEqual(self.client.get(url).status_code, 401)
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], self.expensive_offer.pk)
        self.assertEqual(response.data["title"], "Website Design")

    def test_offerdetail_get_requires_authentication(self):
        """OfferDetail endpoint returns 401 without and 200 with a token."""
        offer_detail = self.expensive_offer.details.first()
        url = reverse("offerdetails-detail", kwargs={"pk": offer_detail.pk})

        self.assertEqual(self.client.get(url).status_code, 401)
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], offer_detail.pk)
        self.assertEqual(response.data["offer_type"], "basic")

    def test_revisions_delivery_and_numeric_prices_in_offer_endpoints(self):
        """Revisions, delivery time and prices are numeric in responses."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        payload = self.offer_payload()
        payload["details"][0].update(
            revisions=-1,
            delivery_time_in_days=1,
            price=120.50)

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, 201)
        basic = next(detail for detail in response.json()[
                     "details"] if detail["offer_type"] == "basic")
        self.assertEqual(basic["revisions"], -1)
        self.assertEqual(basic["delivery_time_in_days"], 1)
        self.assertIsInstance(basic["price"], (int, float))
        self.assertEqual(basic["price"], 120.5)

        detail_url = reverse("offerdetails-detail", kwargs={"pk": basic["id"]})
        detail_response = self.client.get(detail_url)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(detail_response.json()["price"], 120.5)
        self.assertIsInstance(detail_response.json()["price"], (int, float))

        offer_url = reverse(
            "offers-detail",
            kwargs={
                "pk": response.data["id"]})
        patch_response = self.client.patch(
            offer_url,
            {"details": [{"offer_type": "standard",
                          "revisions": -1, "price": "99.25"}]},
            format="json",
        )
        self.assertEqual(patch_response.status_code, 200)
        standard = next(detail for detail in patch_response.json()[
                        "details"] if detail["offer_type"] == "standard")
        self.assertEqual(standard["revisions"], -1)
        self.assertEqual(standard["price"], 99.25)
        self.assertIsInstance(standard["price"], (int, float))

    def test_rejects_revisions_below_minus_one_and_nonpositive_delivery(self):
        """Revisions below -1 and delivery time below 1 return 400."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        offer_url = reverse("offers-detail",
                            kwargs={"pk": self.expensive_offer.pk})

        for field, value in [
                ("revisions", -2),
                ("delivery_time_in_days", 0),
                ("delivery_time_in_days", -1)]:
            with self.subTest(field=field, value=value):
                payload = self.offer_payload()
                payload["details"][0][field] = value
                self.assertEqual(
                    self.client.post(
                        self.url,
                        payload,
                        format="json").status_code,
                    400)
                self.assertEqual(
                    self.client.patch(
                        offer_url,
                        {"details": [{"offer_type": "basic", field: value}]},
                        format="json",
                    ).status_code,
                    400,
                )

    def test_business_owner_can_patch_offer(self):
        """The owner can change the offer title."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        url = reverse("offers-detail", kwargs={"pk": self.expensive_offer.pk})

        response = self.client.patch(
            url,
            {"title": "Updated Website Design"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.expensive_offer.refresh_from_db()
        self.assertEqual(self.expensive_offer.title, "Updated Website Design")

    def test_business_owner_can_patch_one_offer_detail_without_changing_others(
            self):
        """Patching one detail leaves the others unchanged."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        url = reverse("offers-detail", kwargs={"pk": self.expensive_offer.pk})
        basic_detail = self.expensive_offer.details.get(offer_type="basic")
        standard_detail = self.expensive_offer.details.get(
            offer_type="standard")

        response = self.client.patch(
            url,
            {"details": [{"offer_type": "basic", "price": "80.00"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["details"]), 3)
        self.assertEqual(response.data["min_price"], 80)
        basic_detail.refresh_from_db()
        standard_detail.refresh_from_db()
        self.assertEqual(basic_detail.price, Decimal("80.00"))
        self.assertEqual(standard_detail.price, Decimal("400.00"))

    def test_rejects_invalid_detail_type_updates(self):
        """Invalid detail updates return 400."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        url = reverse("offers-detail", kwargs={"pk": self.expensive_offer.pk})
        self.expensive_offer.details.filter(offer_type="premium").delete()
        invalid_details = [
            [{"price": "80.00"}],
            [{"id": self.expensive_offer.details.first().pk,
              "price": "80.00"}],
            [{"offer_type": "premium", "price": "80.00"}],
            [{"offer_type": "basic", "price": "80.00"},
             {"offer_type": "basic", "price": "90.00"}],
            [{"offer_type": "basic"}],
        ]

        for details in invalid_details:
            with self.subTest(details=details):
                response = self.client.patch(
                    url, {"details": details}, format="json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.expensive_offer.details.get(
                offer_type="basic").price,
            Decimal("250.00"))

    def test_rejects_ambiguous_existing_detail_type(self):
        """An offer type matching two details cannot be patched."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        url = reverse("offers-detail", kwargs={"pk": self.expensive_offer.pk})
        self.expensive_offer.details.filter(
            offer_type="standard").update(
            offer_type="basic")

        response = self.client.patch(
            url,
            {"details": [{"offer_type": "basic", "price": "80.00"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        prices = self.expensive_offer.details.filter(
            offer_type="basic").values_list("price", flat=True)
        self.assertEqual(
            set(prices), {Decimal("250.00"), Decimal("400.00")})

    def test_rejects_creating_offer_with_duplicate_detail_types(self):
        """Creating an offer with repeated detail types returns 400."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        payload = self.offer_payload()
        payload["details"][1]["offer_type"] = "basic"

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Offer.objects.count(), 2)

    def test_other_business_cannot_patch_or_delete_offer(self):
        """A different business user gets 403 on patch and delete."""
        other_user = User.objects.create_user(
            username="other_business",
            email="other@example.com",
            password="test-password",
        )
        UserProfile.objects.create(user=other_user, user_type="business")
        token = Token.objects.create(user=other_user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        url = reverse("offers-detail", kwargs={"pk": self.expensive_offer.pk})

        patch_response = self.client.patch(
            url,
            {"title": "Stolen Offer"},
            format="json",
        )
        delete_response = self.client.delete(url)

        self.assertEqual(patch_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)

    def test_business_owner_can_delete_offer_and_its_details(self):
        """Deleting an offer also deletes its details."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        offer_id = self.expensive_offer.pk
        detail_ids = list(
            self.expensive_offer.details.values_list(
                "pk", flat=True))
        url = reverse("offers-detail", kwargs={"pk": offer_id})

        response = self.client.delete(url)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Offer.objects.filter(pk=offer_id).exists())
        self.assertFalse(
            OfferDetail.objects.filter(
                pk__in=detail_ids).exists())

    def test_put_is_not_enabled(self):
        """PUT on an offer returns 405."""
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        url = reverse("offers-detail", kwargs={"pk": self.expensive_offer.pk})

        response = self.client.put(
            url, {"title": "Replacement"}, format="json")

        self.assertEqual(response.status_code, 405)

    def offer_payload(self):
        """Return a valid offer creation payload."""
        return {
            "title": "New Design Offer",
            "image": None,
            "description": "Design package",
            "details": [
                {
                    "title": "Basic",
                    "revisions": 2,
                    "delivery_time_in_days": 5,
                    "price": "100.00",
                    "features": ["Logo"],
                    "offer_type": "basic",
                },
                {
                    "title": "Standard",
                    "revisions": 5,
                    "delivery_time_in_days": 7,
                    "price": "200.00",
                    "features": ["Logo", "Briefpapier"],
                    "offer_type": "standard",
                },
                {
                    "title": "Premium",
                    "revisions": 10,
                    "delivery_time_in_days": 10,
                    "price": "500.00",
                    "features": ["Logo", "Flyer"],
                    "offer_type": "premium",
                },
            ],
        }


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


class ProfileViewTests(APITestCase):
    """Tests for the profile endpoints."""

    def setUp(self):
        """Create a customer with a profile."""
        self.user = User.objects.create_user(
            username="customer",
            email="customer@example.com",
            password="test-password",
        )
        UserProfile.objects.create(
            user=self.user,
            user_type="customer",
            first_name="Casey",
        )
        self.url = reverse("profile-detail", kwargs={"pk": self.user.pk})

    def test_detail_requires_token_and_uses_user_id(self):
        """Profile detail needs a token and is addressed by user id."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"], self.user.pk)
        self.assertEqual(response.data["type"], "customer")
        self.assertEqual(response.data["first_name"], "Casey")

    def test_partial_update_forbidden_for_user_without_profile(self):
        """A user without profile cannot patch another profile."""
        other_user = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="test-password",
        )
        token = Token.objects.create(user=other_user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.patch(self.url, {"first_name": "Changed"})

        self.assertEqual(response.status_code, 403)

    def test_profile_list_routes_and_removed_plural_routes(self):
        """Business and customer lists work; plural routes are gone."""
        business = User.objects.create_user(
            username="business", password="test-password")
        UserProfile.objects.create(user=business, user_type="business")
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        for url, expected_user in [
                ("/api/profiles/business/", business),
                ("/api/profiles/customer/", self.user),
        ]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [profile["user"] for profile in response.data],
                    [expected_user.pk])
                self.assertEqual(self.client.patch(url, {}).status_code, 405)

        for url in ["/api/profiles/", f"/api/profiles/{self.user.pk}/"]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.patch(url, {}).status_code, 404)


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


class RegistrationViewTests(APITestCase):
    """Tests for the registration endpoint."""

    def setUp(self):
        """Prepare the url and a valid payload."""
        self.url = reverse("registration")
        self.payload = {
            "username": "newuser",
            "email": "new@example.com",
            "password": "secret-pass",
            "repeated_password": "secret-pass",
            "type": "customer",
        }

    def test_registration_returns_201_with_token(self):
        """A valid registration returns 201 and the token data."""
        response = self.client.post(self.url, self.payload, format="json")

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="newuser")
        self.assertEqual(response.data["token"], user.auth_token.key)
        self.assertEqual(response.data["user_id"], user.pk)

    def test_registration_creates_profile_with_type(self):
        """Registration creates a profile with the chosen type."""
        self.payload["type"] = "business"
        self.client.post(self.url, self.payload, format="json")

        profile = UserProfile.objects.get(user__username="newuser")
        self.assertEqual(profile.user_type, "business")

    def test_duplicate_username_returns_400(self):
        """A taken username (case-insensitive) is rejected."""
        User.objects.create_user(username="NewUser", email="x@example.com")

        response = self.client.post(self.url, self.payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)

    def test_duplicate_email_returns_400(self):
        """A taken email is rejected."""
        User.objects.create_user(username="other", email="new@example.com")

        response = self.client.post(self.url, self.payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data)

    def test_password_mismatch_returns_400(self):
        """Different passwords are rejected."""
        self.payload["repeated_password"] = "different"

        response = self.client.post(self.url, self.payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("repeated_password", response.data)


class LoginViewTests(APITestCase):
    """Tests for the login endpoint."""

    def setUp(self):
        """Create a user with a password."""
        self.url = reverse("login")
        self.user = User.objects.create_user(
            username="loginuser",
            email="login@example.com",
            password="secret-pass",
        )

    def test_login_returns_200_with_token(self):
        """Correct credentials return 200 and the token."""
        response = self.client.post(
            self.url,
            {"username": "loginuser", "password": "secret-pass"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["token"], self.user.auth_token.key)
        self.assertEqual(response.data["user_id"], self.user.pk)

    def test_wrong_password_returns_400(self):
        """A wrong password is rejected."""
        response = self.client.post(
            self.url,
            {"username": "loginuser", "password": "wrong"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_unknown_username_returns_400(self):
        """An unknown username is rejected."""
        response = self.client.post(
            self.url,
            {"username": "nobody", "password": "secret-pass"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)

    def test_inactive_user_returns_401(self):
        """A user that cannot authenticate gets 401."""
        self.user.is_active = False
        self.user.save()

        response = self.client.post(
            self.url,
            {"username": "loginuser", "password": "secret-pass"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["error"], "Invalid credentials")

    def test_missing_fields_return_400(self):
        """Missing fields are rejected."""
        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(response.status_code, 400)


class ProfileAccessTests(APITestCase):
    """Tests for reading and updating profiles."""

    def setUp(self):
        """Create two customers and authenticate the first."""
        self.user = User.objects.create_user(
            username="owner", email="owner@example.com")
        UserProfile.objects.create(user=self.user, user_type="customer")
        self.other = User.objects.create_user(username="foreign")
        UserProfile.objects.create(user=self.other, user_type="customer")
        self.client.force_authenticate(user=self.user)

    def url(self, user_id):
        """Return the profile url for a user id."""
        return reverse("profile-detail", kwargs={"pk": user_id})

    def test_get_own_profile_returns_200(self):
        """The own profile can be read."""
        response = self.client.get(self.url(self.user.pk))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "owner")

    def test_get_unknown_profile_returns_404(self):
        """An unknown profile returns 404."""
        response = self.client.get(self.url(self.other.pk + 100))

        self.assertEqual(response.status_code, 404)

    def test_patch_own_profile_updates_fields_and_email(self):
        """Patching the own profile changes profile fields and email."""
        response = self.client.patch(
            self.url(self.user.pk),
            {"first_name": "Olli", "email": "new-owner@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["first_name"], "Olli")
        self.assertEqual(response.data["email"], "new-owner@example.com")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new-owner@example.com")

    def test_patch_foreign_profile_returns_403(self):
        """Patching another user's profile returns 403."""
        response = self.client.patch(
            self.url(self.other.pk), {"first_name": "Hack"}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_patch_unknown_profile_returns_404(self):
        """Patching an unknown profile returns 404."""
        response = self.client.patch(
            self.url(self.other.pk + 100), {"first_name": "X"}, format="json")

        self.assertEqual(response.status_code, 404)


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
        self.offer = Offer.objects.create(
            title="Logo", user_details=self.profile)
        self.detail = OfferDetail.objects.create(
            offer=self.offer,
            title="Basic",
            revisions=1,
            delivery_time_in_days=2,
            price=Decimal("10.00"),
            offer_type="basic",
        )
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

    def test_user_profile_str(self):
        """UserProfile shows username and type."""
        self.assertEqual(str(self.profile), "strbusiness (business)")

    def test_offer_str(self):
        """Offer shows title and owner."""
        self.assertEqual(str(self.offer), "Logo by strbusiness")

    def test_offer_detail_str(self):
        """OfferDetail shows title and offer type."""
        self.assertEqual(str(self.detail), "Basic (basic)")

    def test_order_str(self):
        """Order shows id, title and status."""
        self.assertEqual(
            str(self.order), f"Order {self.order.pk} - Order title "
            "(in_progress)")

    def test_review_str(self):
        """Review shows id and rating."""
        self.assertEqual(
            str(self.review), f"Review {self.review.pk} - 5 stars")


class OfferPaginationTests(APITestCase):
    """Tests for the pagination error handling."""

    def setUp(self):
        """Prepare the offer list url."""
        self.url = reverse("offers-list")

    def test_page_size_zero_returns_400(self):
        """A page size below 1 is rejected."""
        response = self.client.get(self.url, {"page_size": 0})

        self.assertEqual(response.status_code, 400)
        self.assertIn("page_size", response.data)

    def test_page_size_above_maximum_returns_400(self):
        """A page size above the maximum is rejected."""
        response = self.client.get(self.url, {"page_size": 101})

        self.assertEqual(response.status_code, 400)
        self.assertIn("page_size", response.data)

    def test_non_numeric_page_size_returns_400(self):
        """A non-numeric page size is rejected."""
        response = self.client.get(self.url, {"page_size": "abc"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("page_size", response.data)

    def test_unknown_page_returns_400(self):
        """A page beyond the last one returns 400 on key page."""
        response = self.client.get(self.url, {"page": 99})

        self.assertEqual(response.status_code, 400)
        self.assertIn("page", response.data)
