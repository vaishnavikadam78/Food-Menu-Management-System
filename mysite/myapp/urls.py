from django.urls import include, path

from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from . import views

app_name = "myapp"
router = DefaultRouter()
# Keep both viewsets on one router so registering orders doesn't replace items.
router.register("items", views.ItemViewSet, basename="item")
router.register("orders", views.OrderViewSet, basename="order")

urlpatterns = [
    path(
        "api/token/",
        TokenObtainPairView.as_view(),
        name="token_obtain_pair",
    ),
    path(
        "api/token/refresh/",
        TokenRefreshView.as_view(),
        name="token_refresh_view",
    ),
    path("api/", include(router.urls)),
    path("", views.index, name="index"),
    path("my-items/", views.my_items, name="my_items"),
    path("<int:id>/", views.detail, name="detail"),
    path("add/", views.create_item, name="create_item"),
    path("checkout/", views.checkout, name="checkout"),
    path("orders/history/", views.order_history, name="order_history"),
    path("update/<int:pk>/", views.ItemUpdateView.as_view(), name="update_item"),
    path("delete/<int:pk>/", views.ItemDeleteView.as_view(), name="delete_item"),
]

