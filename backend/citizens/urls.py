from django.urls import path

from citizens.views import CitizenDashboardView, CitizenProfileView

app_name = "citizens"

urlpatterns = [
    path("me/", CitizenProfileView.as_view(), name="profile"),
    path("me/dashboard/", CitizenDashboardView.as_view(), name="dashboard"),
]
