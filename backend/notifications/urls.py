from django.urls import include, path
from rest_framework.routers import DefaultRouter

from notifications.views import NotificationViewSet

app_name = "notifications"

router = DefaultRouter()
router.register("", NotificationViewSet, basename="notification")

urlpatterns = [path("", include(router.urls))]
