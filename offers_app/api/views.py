from django.db.models import Min
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.filters import SearchFilter
from rest_framework.permissions import IsAuthenticated

from offers_app.models import Offer, OfferDetail

from .filters import OfferFilter
from .pagination import OfferPagination
from .permissions import OfferPermission
from .serializers import (
    OfferDetailSerializer,
    OfferReadSerializer,
    OfferSerializer,
)


class OfferViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """CRUD for offers with filtering, search and pagination."""

    authentication_classes = [TokenAuthentication]
    permission_classes = [OfferPermission]
    throttle_classes = []
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    serializer_class = OfferSerializer
    filterset_class = OfferFilter
    filter_backends = [DjangoFilterBackend, SearchFilter]
    search_fields = ["title", "description"]
    pagination_class = OfferPagination

    def get_queryset(self):
        """Return offers annotated with minimum price and delivery time."""
        return Offer.objects.annotate(
            _min_price=Min("details__price"),
            _min_delivery_time=Min("details__delivery_time_in_days"),
        ).select_related(
            "user_details__user").prefetch_related("details").order_by(
            "-created_at",
            "-pk",
        )

    def perform_create(self, serializer):
        """Save the offer for the requesting user's profile."""
        serializer.save(user_details=self.request.user.profile)

    def get_serializer_class(self):
        """Use the read serializer for list and retrieve."""
        if self.action in ("list", "retrieve"):
            return OfferReadSerializer
        return OfferSerializer


class OfferDetailViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Retrieve a single offer detail."""

    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = []
    queryset = OfferDetail.objects.select_related("offer")
    serializer_class = OfferDetailSerializer
