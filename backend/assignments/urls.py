from django.urls import path

from assignments.views import AssignmentListView, OfficerWorkloadView, RoutingHistoryListView

app_name = "assignments"

urlpatterns = [
    path("", AssignmentListView.as_view(), name="list"),
    path("routing-history/", RoutingHistoryListView.as_view(), name="routing-history"),
    path("workload/", OfficerWorkloadView.as_view(), name="workload"),
]
