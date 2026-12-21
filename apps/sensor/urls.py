from django.conf import settings
from django.conf.urls.static import static
from django.urls import path,include
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register(r'trips', views.TripViewSet, basename='trip')


urlpatterns =[
    path('api/mobile/dashboard/', views.MobileDashboardView.as_view(), name='mobile-dashboard'),
    path('', views.index, name='index'),
    path('map/', views.map, name='map'),
    path('reports/', views.reports, name='reports'),
    path('reports/new/', views.report_edit, name='report-create'),
    path('reports/<int:pk>/', views.report_edit, name='report-edit'),
    path('trips/', views.trips, name='trips'),
    path('trips/new/', views.trip_edit, name='trip-create'),
    path('trips/<int:pk>/', views.trip_edit, name='trip-edit'),
    path('api/', include(router.urls))

]
urlpatterns +=static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
urlpatterns +=static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)