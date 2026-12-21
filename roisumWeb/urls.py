from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from django.urls.conf import include
from django.http import JsonResponse
from apps.accounts.mobile_api import MobileLoginView, MobileLogoutView, MobileRegisterView
from apps.accounts.views import UserProfileView
from apps.reports.navigation import RouteAlertsView, RoutePlanView

urlpatterns = [
    path('api/health/', lambda request: JsonResponse({'status': 'ok', 'api_version': '1'}), name='api-health'),
    path('api/mobile/auth/login/', MobileLoginView.as_view(), name='mobile-login'),
    path('api/mobile/auth/register/', MobileRegisterView.as_view(), name='mobile-register'),
    path('api/mobile/auth/logout/', MobileLogoutView.as_view(), name='mobile-logout'),
    path('api/mobile/profile/', UserProfileView.as_view(), name='mobile-profile'),
    path('api/navigation/routes/', RoutePlanView.as_view(), name='navigation-routes'),
    path('api/navigation/alerts/', RouteAlertsView.as_view(), name='navigation-alerts'),
    path('admin/', admin.site.urls),
    path('', include('apps.sensor.urls')),
    path('', include('apps.reports.urls')),
    path('accounts/', include('apps.accounts.urls')),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
