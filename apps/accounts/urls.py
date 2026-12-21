from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from . import views


urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout', views.logout_view, name='logout'),
    path('register', views.register, name='register'),
    path('profile/', views.profile, name='profile'),
    path('api/user', views.UserProfileView.as_view(), name="user-profile")
]
if not settings.LOCAL_DEVELOPMENT:
    urlpatterns += [
        path("api/auth/", include("dj_rest_auth.urls")),
        path('api/auth/registration/', include('dj_rest_auth.registration.urls')),
    ]
urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
