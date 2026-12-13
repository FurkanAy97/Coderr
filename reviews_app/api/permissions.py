from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsReviewerOrReadOnly(BasePermission):
    """Allow only the reviewer to change or delete a review."""

    def has_object_permission(self, request, view, obj):
        """Allow safe methods; otherwise require the reviewer."""
        if request.method in SAFE_METHODS:
            return True
        return obj.reviewer == request.user
