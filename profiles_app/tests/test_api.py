from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from profiles_app.models import UserProfile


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
