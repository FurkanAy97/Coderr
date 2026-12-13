from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsCustomerToCreate(BasePermission):
    """Allow only customers to create reviews."""

    message = "Only customers can create reviews."

    def has_permission(self, request, view):
        """Check the user's profile for review creation."""
        if request.method != "POST":
            return True
        profile = getattr(request.user, "profile", None)
        return profile is not None and profile.user_type == "customer"


class IsReviewerOrReadOnly(BasePermission):
    """Allow only the reviewer to change or delete a review."""

    def has_object_permission(self, request, view, obj):
        """Allow safe methods; otherwise require the reviewer."""
        if request.method in SAFE_METHODS:
            return True
        return obj.reviewer == request.user
