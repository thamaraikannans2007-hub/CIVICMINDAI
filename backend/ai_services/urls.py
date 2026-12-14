from django.urls import path

from ai_services import views

app_name = "ai_services"

urlpatterns = [
    path("classify/", views.ClassifyView.as_view(), name="classify"),
    path("summarize/", views.SummarizeView.as_view(), name="summarize"),
    path("route/", views.RouteView.as_view(), name="route"),
    path("priority/", views.PriorityView.as_view(), name="priority"),
    path("duplicates/", views.DuplicatesView.as_view(), name="duplicates"),
    path("metrics/", views.ModelMetricsView.as_view(), name="metrics"),
]
