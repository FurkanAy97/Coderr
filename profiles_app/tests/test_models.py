from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from profiles_app.models import UserProfile


class UserProfileStrTests(APITestCase):
    """Tests for the user profile string representation."""

    def setUp(self):
        """Create a business user and profile."""
        user = User.objects.create_user(username="strbusiness")
        self.profile = UserProfile.objects.create(
            user=user, user_type="business")

    def test_user_profile_str(self):
        """UserProfile shows username and type."""
        self.assertEqual(str(self.profile), "strbusiness (business)")
