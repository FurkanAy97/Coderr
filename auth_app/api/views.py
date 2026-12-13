from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.responses import error_response

from .serializers import LoginSerializer, RegistrationSerializer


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
            return error_response(
                "Invalid credentials", status.HTTP_401_UNAUTHORIZED)
        return _auth_response(user, status.HTTP_200_OK)
