from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from analytics import services
from core.permissions import IsGovernmentStaff
from core.responses import ok


class _AnalyticsView(APIView):
    permission_classes = [IsAuthenticated, IsGovernmentStaff]


class OverviewView(_AnalyticsView):
    def get(self, request):
        return ok(services.overview(request.user))


class DepartmentStatsView(_AnalyticsView):
    def get(self, request):
        return ok(
            {
                "by_department": services.by_department(request.user),
                "performance": services.department_performance(request.user),
            }
        )


class CategoryStatsView(_AnalyticsView):
    def get(self, request):
        return ok(services.by_category(request.user))


class PriorityStatsView(_AnalyticsView):
    def get(self, request):
        return ok({"by_priority": services.by_priority(request.user), "by_status": services.by_status(request.user)})


class TrendsView(_AnalyticsView):
    def get(self, request):
        days = int(request.query_params.get("days", 30))
        months = int(request.query_params.get("months", 12))
        return ok(services.trends(request.user, days=days, months=months))


class VerificationOutcomesView(_AnalyticsView):
    def get(self, request):
        return ok(services.verification_outcomes(request.user))


class OfficerWorkloadAnalyticsView(_AnalyticsView):
    def get(self, request):
        return ok(services.officer_workload(request.user))


class GeoView(_AnalyticsView):
    def get(self, request):
        return ok(services.geo_points(request.user))


class MonthlyReportView(_AnalyticsView):
    def get(self, request):
        return ok(services.monthly_report(request.user, month=request.query_params.get("month")))
