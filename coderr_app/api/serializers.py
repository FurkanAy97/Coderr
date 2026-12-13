from rest_framework import serializers

from coderr_app.models import Order, Review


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
