from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase

from profiles_app.models import UserProfile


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
