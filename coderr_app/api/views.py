from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.authentication import TokenAuthentication
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.db.models import Avg, Q, Min
from django.contrib.auth import authenticate
from django.shortcuts import get_object_or_404
from .filters import OfferFilter
from .pagination import OfferPagination
from .permissions import IsReviewerOrReadOnly, OfferPermission
from .serializer import (
    OfferDetailSerializer,
    OfferReadSerializer,
    OfferSerializer,
    OrderCreateSerializer,
    OrderSerializer,
    RegistrationSerializer,
    LoginSerializer,
    ReviewSerializer,
)
from coderr_app.models import Offer, OfferDetail, Order, Review, UserProfile


class RegistrationView(APIView):
    def post(self, request, *args, **kwargs):
        serializer = RegistrationSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.save()
        token, _ = Token.objects.get_or_create(user=user)

        return Response(
            {
                "token": token.key,
                "username": user.username,
                "email": user.email,
                "user_id": user.id,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    def post(self, request, *args, **kwargs):
        serializer = LoginSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )

        if user is None:
            return Response(
                {"error": "Invalid credentials"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        token, _ = Token.objects.get_or_create(user=user)

        return Response(
            {
                "token": token.key,
                "username": user.username,
                "email": user.email,
                "user_id": user.id,
            },
            status=status.HTTP_200_OK,
        )


class ProfileView(viewsets.ViewSet):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def list(self, request):
        profiles = UserProfile.objects.all().select_related("user")
        return Response(
            [self._profile_data(profile) for profile in profiles],
            status=status.HTTP_200_OK,
        )

    def retrieve(self, request, pk=None):
        try:
            profile = UserProfile.objects.get(user_id=pk)
        except UserProfile.DoesNotExist:
            return Response(
                {"error": "Profile not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(self._profile_data(profile), status=status.HTTP_200_OK)

    def _profile_data(self, profile):
        return {
            "user": profile.user.id,
            "username": profile.user.username,
            "email": profile.user.email,
            "type": profile.user_type,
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
        profiles = UserProfile.objects.filter(
            user_type="business").select_related("user")
        return Response(
            [self._profile_data(profile) for profile in profiles],
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="customer")
    def customer(self, request):
        profiles = UserProfile.objects.filter(
            user_type="customer").select_related("user")
        return Response(
            [self._profile_data(profile) for profile in profiles],
            status=status.HTTP_200_OK,
        )

    def partial_update(self, request, pk=None):
        try:
            profile = UserProfile.objects.get(user_id=pk)
        except UserProfile.DoesNotExist:
            return Response(
                {"error": "Profile not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if profile.user_id != request.user.id:
            return Response(
                {"error": "You can only update your own profile"},
                status=status.HTTP_403_FORBIDDEN,
            )

        for field in [
            "first_name",
            "last_name",
            "location",
            'email',
            "tel",
            "description",
            "working_hours",
        ]:
            if field in request.data:
                if field == 'email':
                    profile.user.email = request.data[field]
                    profile.user.save()
                else:
                    setattr(profile, field, request.data[field])

        profile.save()

        return Response(
            self._profile_data(profile),
            status=status.HTTP_200_OK,
        )


class OfferViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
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
        return Offer.objects.annotate(
            _min_price=Min("details__price"),
            _min_delivery_time=Min("details__delivery_time_in_days"),
        ).select_related("user_details__user").prefetch_related("details").order_by(
            "-created_at",
            "-pk",
        )

    def perform_create(self, serializer):
        serializer.save(user_details=self.request.user.profile)

    def get_serializer_class(self):
        if self.action in ("list", "retrieve"):
            return OfferReadSerializer
        return OfferSerializer


class OfferDetailViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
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
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = []
    http_method_names = ["get", "post", "patch", "head", "options"]
    serializer_class = OrderSerializer

    def get_queryset(self):
        return Order.objects.filter(
            Q(customer_user__user=self.request.user)
            | Q(business_user__user=self.request.user)
        ).select_related("customer_user__user", "business_user__user").order_by(
            "-created_at",
            "-pk",
        )

    def create(self, request, *args, **kwargs):
        profile = getattr(request.user, "profile", None)
        if profile is None or profile.user_type != "customer":
            return Response(
                {"error": "Only customers can create orders"},
                status=status.HTTP_403_FORBIDDEN,
            )

        input_serializer = OrderCreateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        try:
            offer_detail = OfferDetail.objects.select_related("offer__user_details").get(
                pk=input_serializer.validated_data["offer_detail_id"]
            )
        except OfferDetail.DoesNotExist:
            return Response(
                {"error": "Offer detail not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        order = Order.objects.create(
            customer_user=profile,
            business_user=offer_detail.offer.user_details,
            title=offer_detail.title,
            revisions=offer_detail.revisions,
            price=offer_detail.price,
            delivery_time_in_days=offer_detail.delivery_time_in_days,
            features=offer_detail.features,
            offer_type=offer_detail.offer_type,
        )
        serializer = self.get_serializer(order)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None, *args, **kwargs):
        order = self.get_object()

        if order.business_user.user != request.user:
            return Response(
                {"error": "Only the business user of this order can update it"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = self.get_serializer(
            order, data={"status": request.data.get("status")}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class OrderCountView(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        business_profile = get_object_or_404(
            UserProfile, user_id=pk, user_type="business")
        order_count = Order.objects.filter(
            business_user=business_profile,
            status="in_progress",
        ).count()
        return Response({"order_count": order_count})


class CompletedOrderCountView(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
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
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated, IsReviewerOrReadOnly]
    serializer_class = ReviewSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filter_backends = [OrderingFilter]
    ordering_fields = ["updated_at", "rating"]
    queryset = Review.objects.all()

    def get_queryset(self):
        queryset = Review.objects.all()
        business_user_id = self.request.query_params.get("business_user_id")
        reviewer_id = self.request.query_params.get("reviewer_id")
        if business_user_id:
            queryset = queryset.filter(business_user__id=business_user_id)
        if reviewer_id:
            queryset = queryset.filter(reviewer__id=reviewer_id)
        return queryset

    def perform_create(self, serializer):
        profile = getattr(self.request.user, "profile", None)
        if profile is None or profile.user_type != "customer":
            raise NotAuthenticated("Only customers can create reviews.")
        if Review.objects.filter(
            business_user=serializer.validated_data["business_user"],
            reviewer=self.request.user,
        ).exists():
            raise PermissionDenied("You have already reviewed this business user.")
        serializer.save(reviewer=self.request.user)


class BaseInfoView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        average = Review.objects.aggregate(value=Avg("rating"))["value"]
        return Response({
            "review_count": Review.objects.count(),
            "average_rating": round(average, 1) if average is not None else 0,
            "business_profile_count": UserProfile.objects.filter(
                user_type="business").count(),
            "offer_count": Offer.objects.count(),
        })
