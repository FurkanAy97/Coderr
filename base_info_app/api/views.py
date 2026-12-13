from django.db.models import Avg
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from offers_app.models import Offer
from profiles_app.models import UserProfile
from reviews_app.models import Review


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
