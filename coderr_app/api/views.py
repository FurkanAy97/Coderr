from django.db.models import Avg
from rest_framework import mixins, viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.filters import OrderingFilter
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from coderr_app.models import Review
from offers_app.models import Offer
from profiles_app.models import UserProfile

from .permissions import IsReviewerOrReadOnly
from .serializers import ReviewSerializer


class ReviewViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Create, list, update and delete reviews."""

    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated, IsReviewerOrReadOnly]
    serializer_class = ReviewSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filter_backends = [OrderingFilter]
    ordering_fields = ["updated_at", "rating"]
    queryset = Review.objects.all()

    def get_queryset(self):
        """Filter reviews by business_user_id and reviewer_id."""
        queryset = Review.objects.all()
        business_user_id = self.request.query_params.get("business_user_id")
        reviewer_id = self.request.query_params.get("reviewer_id")
        if business_user_id:
            queryset = queryset.filter(business_user__id=business_user_id)
        if reviewer_id:
            queryset = queryset.filter(reviewer__id=reviewer_id)
        return queryset

    def perform_create(self, serializer):
        """Let customers review a business user once."""
        profile = getattr(self.request.user, "profile", None)
        if profile is None or profile.user_type != "customer":
            raise NotAuthenticated("Only customers can create reviews.")
        if Review.objects.filter(
            business_user=serializer.validated_data["business_user"],
            reviewer=self.request.user,
        ).exists():
            raise PermissionDenied(
                "You have already reviewed this business user.")
        serializer.save(reviewer=self.request.user)


class BaseInfoView(APIView):
    """Public platform statistics."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Return review, rating, business and offer counts."""
        average = Review.objects.aggregate(value=Avg("rating"))["value"]
        return Response({
            "review_count": Review.objects.count(),
            "average_rating": round(average, 1) if average is not None else 0,
            "business_profile_count": UserProfile.objects.filter(
                user_type="business").count(),
            "offer_count": Offer.objects.count(),
        })
