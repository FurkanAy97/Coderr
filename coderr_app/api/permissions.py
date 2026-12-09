from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsBusinessProfile(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated
            and hasattr(request.user, "profile")
            and request.user.profile.user_type == "business"
        )

    def has_object_permission(self, request, view, obj):
        return obj.user_details.user_id == request.user.id


class OfferPermission(BasePermission):
    def has_permission(self, request, view):
        if view.action == "list":
            return True
        if view.action == "retrieve":
            if request.user.is_authenticated:
                return True
        if view.action in ("create", "update", "partial_update", "destroy"):
            return IsBusinessProfile().has_permission(request, view)
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if view.action in ("update", "partial_update", "destroy"):
            return IsBusinessProfile().has_object_permission(request, view, obj)
        return True


class IsReviewerOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return obj.reviewer == request.user
