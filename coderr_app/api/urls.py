from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views


router = DefaultRouter()
router.register(r"offers", views.OfferViewSet, basename="offers")
router.register(
    r"offerdetails",
    views.OfferDetailViewSet,
    basename="offerdetails")
router.register(r"orders", views.OrderViewSet, basename="orders")
router.register(r"reviews", views.ReviewViewSet, basename="reviews")


urlpatterns = [
    path("", include(router.urls)),
    path(
        "registration/",
        views.RegistrationView.as_view(),
        name="registration"),
    path("login/", views.LoginView.as_view(), name="login"),
    path(
        "profile/<int:pk>/",
        views.ProfileView.as_view(
            {"get": "retrieve", "patch": "partial_update"}
        ),
        name="profile-detail",
    ),
    path(
        "profiles/business/",
        views.ProfileView.as_view({"get": "business"}),
        name="profiles-business",
    ),
    path(
        "profiles/customer/",
        views.ProfileView.as_view({"get": "customer"}),
        name="profiles-customer",
    ),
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
    path("base-info/", views.BaseInfoView.as_view(), name="base-info"),
]
