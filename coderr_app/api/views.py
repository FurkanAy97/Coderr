from django.contrib.auth import authenticate
from django.db.models import Avg, Min, Q
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from coderr_app.models import Offer, OfferDetail, Order, Review, UserProfile

from .filters import OfferFilter
from .pagination import OfferPagination
from .permissions import IsReviewerOrReadOnly, OfferPermission
from .serializers import (
    OfferDetailSerializer,
    OfferReadSerializer,
    OfferSerializer,
    OrderCreateSerializer,
    OrderSerializer,
    RegistrationSerializer,
    LoginSerializer,
    ReviewSerializer,
)


def _error_response(message, http_status):
    """Return an error message as JSON with the given status."""
    return Response({"error": message}, status=http_status)


def _invalid_response(serializer):
    """Return the serializer errors with status 400."""
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


def _auth_response(user, http_status):
    """Return the user's token data with the given status."""
    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {
            "token": token.key,
            "username": user.username,
            "email": user.email,
            "user_id": user.id,
        },
        status=http_status,
    )


class RegistrationView(APIView):
    """Register a new user and return an auth token."""

    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        """Create the user and return the token."""
        serializer = RegistrationSerializer(data=request.data)
        if not serializer.is_valid():
            return _invalid_response(serializer)
        user = serializer.save()
        return _auth_response(user, status.HTTP_201_CREATED)


class LoginView(APIView):
    """Authenticate a user and return an auth token."""

    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        """Check the credentials and return the token."""
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            return _invalid_response(serializer)
        user = authenticate(
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            return _error_response(
                "Invalid credentials", status.HTTP_401_UNAUTHORIZED)
        return _auth_response(user, status.HTTP_200_OK)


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
            return _error_response(
                "Profile not found", status.HTTP_404_NOT_FOUND)
        if profile.user_id != request.user.id:
            return _error_response(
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
            return _error_response(
                "Only customers can create orders",
                status.HTTP_403_FORBIDDEN)
        offer_detail = self._get_offer_detail(request.data)
        if offer_detail is None:
            return _error_response(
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
            return _error_response(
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
