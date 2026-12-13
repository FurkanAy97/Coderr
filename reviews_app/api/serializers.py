from rest_framework import serializers

from reviews_app.models import Review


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
