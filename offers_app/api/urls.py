from django.urls import include, path
from rest_framework.routers import SimpleRouter
from rest_framework.urlpatterns import format_suffix_patterns

from . import views


router = SimpleRouter()
router.register(r"offers", views.OfferViewSet, basename="offers")
router.register(
    r"offerdetails",
    views.OfferDetailViewSet,
    basename="offerdetails")

urlpatterns = [path("", include(format_suffix_patterns(router.urls)))]
