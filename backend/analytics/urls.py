from django.urls import path

from analytics import views

app_name = "analytics"

urlpatterns = [
    path("overview/", views.OverviewView.as_view(), name="overview"),
    path("departments/", views.DepartmentStatsView.as_view(), name="departments"),
    path("categories/", views.CategoryStatsView.as_view(), name="categories"),
    path("priorities/", views.PriorityStatsView.as_view(), name="priorities"),
    path("trends/", views.TrendsView.as_view(), name="trends"),
    path("verification/", views.VerificationOutcomesView.as_view(), name="verification"),
    path("officers/", views.OfficerWorkloadAnalyticsView.as_view(), name="officers"),
    path("geo/", views.GeoView.as_view(), name="geo"),
    path("monthly-report/", views.MonthlyReportView.as_view(), name="monthly-report"),
]
