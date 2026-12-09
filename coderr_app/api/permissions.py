from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsBusinessProfile(BasePermission):
    """Allow only authenticated users with a business profile."""

    def has_permission(self, request, view):
        """Check that the user is an authenticated business user."""
        return (
            request.user.is_authenticated
            and hasattr(request.user, "profile")
            and request.user.profile.user_type == "business"
        )

    def has_object_permission(self, request, view, obj):
        """Check that the offer belongs to the requesting user."""
        return obj.user_details.user_id == request.user.id


class OfferPermission(BasePermission):
    """Permissions per offer action (public list, business writes)."""

    def has_permission(self, request, view):
        """Check access depending on the view action."""
        if view.action == "list":
            return True
        if view.action == "retrieve":
            if request.user.is_authenticated:
                return True
        if view.action in ("create", "update", "partial_update", "destroy"):
            return IsBusinessProfile().has_permission(request, view)
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        """Allow writes only to the offer's owner."""
        if view.action in ("update", "partial_update", "destroy"):
            return IsBusinessProfile().has_object_permission(
                request, view, obj)
        return True


class IsReviewerOrReadOnly(BasePermission):
    """Allow only the reviewer to change or delete a review."""

    def has_object_permission(self, request, view, obj):
        """Allow safe methods; otherwise require the reviewer."""
        if request.method in SAFE_METHODS:
            return True
        return obj.reviewer == request.user
