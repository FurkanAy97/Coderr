from django.urls import include, path
from rest_framework.routers import SimpleRouter
from rest_framework.urlpatterns import format_suffix_patterns

from . import views


router = SimpleRouter()
router.register(r"orders", views.OrderViewSet, basename="orders")

urlpatterns = [
    path("", include(format_suffix_patterns(router.urls))),
    path(
        "order-count/<int:pk>/",
        views.OrderCountView.as_view(),
        name="order-count",
    ),
    path(
        "completed-order-count/<int:pk>/",
        views.CompletedOrderCountView.as_view(),
        name="completed-order-count",
    ),
]
