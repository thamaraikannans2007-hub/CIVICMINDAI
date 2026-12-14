from django.urls import include, path
from rest_framework.routers import DefaultRouter

from complaints.views import ComplaintViewSet

app_name = "complaints"

router = DefaultRouter()
router.register("", ComplaintViewSet, basename="complaint")

urlpatterns = [path("", include(router.urls))]
