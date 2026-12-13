from django.urls import path

from . import views


urlpatterns = [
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
]
