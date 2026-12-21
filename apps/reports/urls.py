from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from .views import CategoriesByReportTypeView, ReportTypesView, ReportsOnRoadView, ReportListCreateView, ReportDetailView

urlpatterns = [
    path('api/reports/', ReportListCreateView.as_view(), name='report-list-create'),
    path('api/reports/<int:pk>/', ReportDetailView.as_view(), name='report-detail'),
    path('api/resources/report-types', ReportTypesView.as_view(), name='report-types'),
    path('api/resources/categories/', CategoriesByReportTypeView.as_view(), name='categories-for-report-types'),
    path('api/reports/on-road/', ReportsOnRoadView.as_view(), name='reports-on-road'),
]
urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
