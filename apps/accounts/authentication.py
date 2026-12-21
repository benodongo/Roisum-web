from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


class MobileTokenAuthentication(TokenAuthentication):
    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if token.created + settings.MOBILE_TOKEN_LIFETIME <= timezone.now():
            raise AuthenticationFailed("Your session has expired. Please sign in again.")
        return user, token
