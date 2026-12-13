from django.contrib.auth.models import User
from rest_framework import serializers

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
