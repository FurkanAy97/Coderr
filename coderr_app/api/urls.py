from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views


class APIRouter(DefaultRouter):
    """Keep the original API root links after splitting the routers."""

    def get_api_root_view(self, api_urls=None):
        """Include offers alongside the routes registered here."""
        api_root_dict = {
            "offers": "offers-list",
            "offerdetails": "offerdetails-list",
            "orders": "orders-list",
        }
        list_name = self.routes[0].name
        for prefix, _, basename in self.registry:
            api_root_dict[prefix] = list_name.format(basename=basename)
        return self.APIRootView.as_view(api_root_dict=api_root_dict)


router = APIRouter()
router.register(r"reviews", views.ReviewViewSet, basename="reviews")


urlpatterns = [
    path("", include(router.urls)),
    path("base-info/", views.BaseInfoView.as_view(), name="base-info"),
]
