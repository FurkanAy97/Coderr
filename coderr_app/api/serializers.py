from django.contrib.auth.models import User
from django.db import transaction
from rest_framework import serializers

from coderr_app.models import Offer, OfferDetail, Order, Review
from profiles_app.models import UserProfile


class RegistrationSerializer(serializers.Serializer):
    """Validate registration data and create user plus profile."""

    username = serializers.CharField(max_length=100)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    repeated_password = serializers.CharField(write_only=True)
    type = serializers.ChoiceField(
        choices=[("customer", "Customer"), ("business", "Business")],
    )

    def validate_email(self, value):
        """Reject an email that is already registered."""
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Email is already in use")
        return value

    def validate_username(self, value):
        """Reject a username that is already registered."""
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Username is already in use")
        return value

    def validate(self, data):
        """Ensure both passwords match."""
        if data["password"] != data["repeated_password"]:
            raise serializers.ValidationError(
                {"repeated_password": "Passwords do not match"}
            )
        return data

    def create(self, validated_data):
        """Create the user and the matching profile."""
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
        )

        UserProfile.objects.create(
            user=user,
            user_type=validated_data["type"],
        )

        return user


class LoginSerializer(serializers.Serializer):
    """Validate login credentials."""

    username = serializers.CharField(max_length=100)
    password = serializers.CharField(write_only=True)

    def validate_username(self, value):
        """Ensure the username exists."""
        if not User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                "User with this username does not exist")
        return value

    def validate(self, data):
        """Check username and password together."""
        username = data.get("username")
        password = data.get("password")

        if username and password:
            self._check_credentials(username, password)

        return data

    def _check_credentials(self, username, password):
        """Raise a validation error for wrong credentials."""
        try:
            user = User.objects.get(username__iexact=username)
        except User.DoesNotExist:
            raise serializers.ValidationError(
                "Invalid username or password")

        if not user.check_password(password):
            raise serializers.ValidationError(
                "Invalid username or password")


class OfferDetailSerializer(serializers.ModelSerializer):
    """Full representation of an offer detail."""

    id = serializers.IntegerField(required=False)
    price = serializers.DecimalField(
        max_digits=10, decimal_places=2, coerce_to_string=False)

    class Meta:
        model = OfferDetail
        fields = [
            "id",
            "title",
            "revisions",
            "delivery_time_in_days",
            "price",
            "features",
            "offer_type",
        ]
        read_only_fields = ["id"]


class OfferDetailLinkSerializer(serializers.ModelSerializer):
    """Compact offer detail with id and url."""

    url = serializers.SerializerMethodField()

    def get_url(self, obj):
        """Return the relative url of the offer detail."""
        return f"/offerdetails/{obj.id}/"

    class Meta:
        model = OfferDetail
        fields = ["id", "url"]


class OfferUserDetailsSerializer(serializers.ModelSerializer):
    """Basic owner information shown inside an offer."""

    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = UserProfile
        fields = ["first_name", "last_name", "username"]


class OfferSerializer(serializers.ModelSerializer):
    """Create, update and display offers with their details."""

    user = serializers.IntegerField(
        source="user_details.user_id", read_only=True)
    user_details = OfferUserDetailsSerializer(read_only=True)
    details = OfferDetailSerializer(many=True)
    min_price = serializers.SerializerMethodField()
    min_delivery_time = serializers.SerializerMethodField()

    class Meta:
        model = Offer
        fields = [
            "id",
            "user",
            "title",
            "image",
            "description",
            "created_at",
            "updated_at",
            "details",
            "min_price",
            "min_delivery_time",
            "user_details",
        ]
        read_only_fields = ["id", "user",
                            "created_at", "updated_at", "user_details"]

    def validate_title(self, value):
        """Reject a title the user already uses for another offer."""
        profile = self._writing_profile()
        if profile and self._title_taken(profile, value):
            raise serializers.ValidationError(
                "You already have an offer with this title."
            )
        return value

    def _writing_profile(self):
        """Return the profile of the user writing, if any."""
        request = self.context.get("request")
        if not (
            request
            and request.method in ("POST", "PUT", "PATCH")
            and request.user.is_authenticated
        ):
            return None
        return getattr(request.user, "profile", None)

    def _title_taken(self, profile, title):
        """Check whether the profile already has an offer with the title."""
        matching_offers = Offer.objects.filter(
            user_details=profile,
            title__iexact=title,
        )
        if self.instance:
            matching_offers = matching_offers.exclude(pk=self.instance.pk)
        return matching_offers.exists()

    def validate_details(self, value):
        """Validate details for creation or update."""
        if self.instance is None:
            return self._validate_new_details(value)
        return self._validate_detail_updates(value)

    def _validate_new_details(self, value):
        """Require exactly three id-less details."""
        if len(value) != 3:
            raise serializers.ValidationError(
                "An offer must contain exactly 3 details."
            )
        if any("id" in detail_data for detail_data in value):
            raise serializers.ValidationError(
                "Detail IDs are assigned by the server "
                "when creating an offer."
            )
        self._check_unique_types(value)
        return value

    def _check_unique_types(self, value):
        """Ensure each offer type appears only once."""
        types = [detail_data["offer_type"] for detail_data in value]
        if len(types) != len(set(types)):
            raise serializers.ValidationError(
                "Each offer type may only appear once."
            )

    def _validate_detail_updates(self, value):
        """Validate every detail of a partial update."""
        if not value:
            raise serializers.ValidationError(
                "Provide at least one detail to update.")

        existing_types = list(
            self.instance.details.values_list("offer_type", flat=True))
        received_types = set()
        for detail_data in value:
            self._validate_detail_update(
                detail_data, existing_types, received_types)
        return value

    def _validate_detail_update(
            self, detail_data, existing_types, received_types):
        """Validate a single detail update."""
        detail_type = detail_data.get("offer_type")
        self._check_detail_identity(detail_data, detail_type, existing_types)
        if detail_type in received_types:
            raise serializers.ValidationError(
                f"Offer type {detail_type} was included more than once."
            )
        if len(detail_data) == 1:
            raise serializers.ValidationError(
                "Provide at least one field to update "
                f"for offer type {detail_type}.")
        received_types.add(detail_type)

    def _check_detail_identity(self, detail_data, detail_type, existing_types):
        """Ensure the detail is identified by one existing offer_type."""
        if "id" in detail_data:
            raise serializers.ValidationError(
                "Use offer_type instead of id to update a detail."
            )
        if detail_type is None:
            raise serializers.ValidationError(
                "Each detail update must include its offer_type."
            )
        if existing_types.count(detail_type) != 1:
            raise serializers.ValidationError(
                f"Offer type {detail_type} must identify exactly one detail."
            )

    def get_min_price(self, offer):
        """Return the annotated or computed minimum price."""
        if hasattr(offer, "_min_price"):
            return offer._min_price
        return offer.min_price

    def get_min_delivery_time(self, offer):
        """Return the annotated or computed minimum delivery time."""
        if hasattr(offer, "_min_delivery_time"):
            return offer._min_delivery_time
        return offer.min_delivery_time

    @transaction.atomic
    def create(self, validated_data):
        """Create the offer together with its details."""
        details_data = validated_data.pop("details")
        offer = Offer.objects.create(**validated_data)
        OfferDetail.objects.bulk_create(
            [OfferDetail(offer=offer, **detail_data)
             for detail_data in details_data]
        )
        return offer

    @transaction.atomic
    def update(self, instance, validated_data):
        """Update the offer fields and any provided details."""
        details_data = validated_data.pop("details", None)

        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()

        if details_data is not None:
            self._update_details(instance, details_data)

        return instance

    def _update_details(self, instance, details_data):
        """Update details by offer type and clear cached values."""
        for detail_data in details_data:
            detail_type = detail_data.pop("offer_type")
            OfferDetail.objects.filter(
                offer=instance,
                offer_type=detail_type,
            ).update(**detail_data)
        instance.__dict__.pop("_min_price", None)
        instance.__dict__.pop("_min_delivery_time", None)
        getattr(instance, "_prefetched_objects_cache",
                {}).pop("details", None)


class OfferReadSerializer(OfferSerializer):
    """Offer representation with links instead of full details."""

    details = OfferDetailLinkSerializer(many=True, read_only=True)


class OrderCreateSerializer(serializers.Serializer):
    """Input for creating an order from an offer detail."""

    offer_detail_id = serializers.IntegerField(min_value=1)


class OrderSerializer(serializers.ModelSerializer):
    """Representation of an order."""

    customer_user = serializers.IntegerField(
        source="customer_user.user_id", read_only=True)
    business_user = serializers.IntegerField(
        source="business_user.user_id", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "customer_user",
            "business_user",
            "title",
            "revisions",
            "delivery_time_in_days",
            "price",
            "features",
            "offer_type",
            "status",
            "created_at",
            "updated_at",
        ]


class OrderCountSerializer(serializers.Serializer):
    """Output of the order count endpoints."""

    order_count = serializers.IntegerField()


class ReviewSerializer(serializers.ModelSerializer):
    """Representation of a review."""

    def validate_business_user(self, value):
        """Allow only business users and no change on update."""
        if self.instance is not None:
            raise serializers.ValidationError(
                "business_user cannot be changed.")
        profile = getattr(value, "profile", None)
        if profile is None or profile.user_type != "business":
            raise serializers.ValidationError(
                "only business users are allowed.")
        return value

    class Meta:
        model = Review
        fields = ["id", "business_user", "reviewer", "rating",
                  "description", "created_at", "updated_at"]
        read_only_fields = ["id", "reviewer", "created_at", "updated_at"]
