from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.inventory.views import (
    DashboardSummaryView,
    InventoryValuationReportView,
    LowStockReportView,
    MovementHistoryReportView,
    StockMovementViewSet,
    StockSummaryPerWarehouseReportView,
)

router = DefaultRouter()
router.register("stock-movements", StockMovementViewSet, basename="stock-movement")

urlpatterns = [
    path("dashboard/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("reports/stock-summary/", StockSummaryPerWarehouseReportView.as_view(), name="report-stock-summary"),
    path("reports/low-stock/", LowStockReportView.as_view(), name="report-low-stock"),
    path("reports/movements/", MovementHistoryReportView.as_view(), name="report-movements"),
    path("reports/valuation/", InventoryValuationReportView.as_view(), name="report-valuation"),
    path("", include(router.urls)),
]
