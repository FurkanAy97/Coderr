from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.responses import error_response
from offers_app.models import OfferDetail
from orders_app.models import Order
from profiles_app.models import UserProfile

from .serializers import OrderCreateSerializer, OrderSerializer


class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """List, create and update the user's own orders."""

    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = []
    http_method_names = ["get", "post", "patch", "head", "options"]
    serializer_class = OrderSerializer

    def get_queryset(self):
        """Return only orders of the requesting user."""
        return Order.objects.filter(
            Q(customer_user__user=self.request.user)
            | Q(business_user__user=self.request.user)
        ).select_related(
            "customer_user__user", "business_user__user").order_by(
            "-created_at",
            "-pk",
        )

    def create(self, request, *args, **kwargs):
        """Create an order from an offer detail (customers only)."""
        profile = getattr(request.user, "profile", None)
        if profile is None or profile.user_type != "customer":
            return error_response(
                "Only customers can create orders",
                status.HTTP_403_FORBIDDEN)
        offer_detail = self._get_offer_detail(request.data)
        if offer_detail is None:
            return error_response(
                "Offer detail not found", status.HTTP_404_NOT_FOUND)
        order = self._create_order(profile, offer_detail)
        return Response(
            self.get_serializer(order).data, status=status.HTTP_201_CREATED)

    def _get_offer_detail(self, data):
        """Return the requested offer detail or None."""
        input_serializer = OrderCreateSerializer(data=data)
        input_serializer.is_valid(raise_exception=True)
        try:
            return OfferDetail.objects.select_related(
                "offer__user_details").get(
                pk=input_serializer.validated_data["offer_detail_id"])
        except OfferDetail.DoesNotExist:
            return None

    def _create_order(self, profile, offer_detail):
        """Create an order as a copy of the offer detail."""
        return Order.objects.create(
            customer_user=profile,
            business_user=offer_detail.offer.user_details,
            title=offer_detail.title,
            revisions=offer_detail.revisions,
            price=offer_detail.price,
            delivery_time_in_days=offer_detail.delivery_time_in_days,
            features=offer_detail.features,
            offer_type=offer_detail.offer_type,
        )

    def partial_update(self, request, pk=None, *args, **kwargs):
        """Let the order's business user change its status."""
        order = self.get_object()
        if order.business_user.user != request.user:
            return error_response(
                "Only the business user of this order can update it",
                status.HTTP_403_FORBIDDEN)
        serializer = self.get_serializer(
            order, data={"status": request.data.get("status")}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class OrderCountView(APIView):
    """Count a business user's in-progress orders."""

    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        """Return the in-progress order count."""
        business_profile = get_object_or_404(
            UserProfile, user_id=pk, user_type="business")
        order_count = Order.objects.filter(
            business_user=business_profile,
            status="in_progress",
        ).count()
        return Response({"order_count": order_count})


class CompletedOrderCountView(APIView):
    """Count a business user's completed orders."""

    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        """Return the completed order count."""
        business_profile = get_object_or_404(
            UserProfile, user_id=pk, user_type="business")
        order_count = Order.objects.filter(
            business_user=business_profile,
            status="completed",
        ).count()
        return Response({"completed_order_count": order_count})
