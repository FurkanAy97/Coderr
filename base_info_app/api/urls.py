from django.urls import path
from rest_framework.routers import APIRootView
from rest_framework.urlpatterns import format_suffix_patterns

from . import views


api_root = APIRootView.as_view(api_root_dict={
    "offers": "offers-list",
    "offerdetails": "offerdetails-list",
    "orders": "orders-list",
    "reviews": "reviews-list",
})

urlpatterns = format_suffix_patterns([
    path("", api_root, name="api-root"),
]) + [
    path("base-info/", views.BaseInfoView.as_view(), name="base-info"),
]
