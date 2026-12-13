from rest_framework import serializers

from orders_app.models import Order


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
