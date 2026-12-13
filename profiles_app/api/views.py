from rest_framework import status, viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.responses import error_response
from profiles_app.models import UserProfile


class ProfileView(viewsets.ViewSet):
    """List, show and update user profiles."""

    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]
    UPDATABLE_FIELDS = [
        "first_name",
        "last_name",
        "location",
        "email",
        "tel",
        "description",
        "working_hours",
    ]

    def list(self, request):
        """Return all profiles."""
        profiles = UserProfile.objects.all().select_related("user")
        return Response(
            [self._profile_data(profile) for profile in profiles],
            status=status.HTTP_200_OK,
        )

    def retrieve(self, request, pk=None):
        """Return a single profile by user id."""
        try:
            profile = UserProfile.objects.get(user_id=pk)
        except UserProfile.DoesNotExist:
            return Response(
                {"error": "Profile not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            self._profile_data(profile), status=status.HTTP_200_OK)

    def _profile_data(self, profile):
        """Return the full profile representation."""
        return {
            **self._account_fields(profile),
            **self._detail_fields(profile),
        }

    def _account_fields(self, profile):
        """Return the account-related profile fields."""
        return {
            "user": profile.user.id,
            "username": profile.user.username,
            "email": profile.user.email,
            "type": profile.user_type,
        }

    def _detail_fields(self, profile):
        """Return the personal profile fields."""
        return {
            "first_name": profile.first_name or "",
            "last_name": profile.last_name or "",
            "file": profile.file.url if profile.file else None,
            "location": profile.location or "",
            "tel": profile.tel or "",
            "description": profile.description or "",
            "working_hours": profile.working_hours or "",
            "created_at": profile.created_at,
            "updated_at": profile.updated_at,
        }

    @action(detail=False, methods=["get"], url_path="business")
    def business(self, request):
        """Return all business profiles."""
        profiles = UserProfile.objects.filter(
            user_type="business").select_related("user")
        return Response(
            [self._profile_data(profile) for profile in profiles],
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="customer")
    def customer(self, request):
        """Return all customer profiles."""
        profiles = UserProfile.objects.filter(
            user_type="customer").select_related("user")
        return Response(
            [self._profile_data(profile) for profile in profiles],
            status=status.HTTP_200_OK,
        )

    def partial_update(self, request, pk=None):
        """Update the requesting user's own profile."""
        profile = UserProfile.objects.filter(user_id=pk).first()
        if profile is None:
            return error_response(
                "Profile not found", status.HTTP_404_NOT_FOUND)
        if profile.user_id != request.user.id:
            return error_response(
                "You can only update your own profile",
                status.HTTP_403_FORBIDDEN,
            )
        self._apply_changes(profile, request.data)
        return Response(
            self._profile_data(profile), status=status.HTTP_200_OK)

    def _apply_changes(self, profile, data):
        """Apply the provided fields and save the profile."""
        for field in self.UPDATABLE_FIELDS:
            if field in data:
                self._set_field(profile, field, data[field])
        profile.save()

    def _set_field(self, profile, field, value):
        """Set one field; the email lives on the user."""
        if field == "email":
            profile.user.email = value
            profile.user.save()
        else:
            setattr(profile, field, value)
