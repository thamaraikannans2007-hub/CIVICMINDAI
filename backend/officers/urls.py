from django.urls import include, path
from rest_framework.routers import DefaultRouter

from officers.views import OfficerViewSet

app_name = "officers"

router = DefaultRouter()
router.register("", OfficerViewSet, basename="officer")

urlpatterns = [path("", include(router.urls))]
