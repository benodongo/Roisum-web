from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.forms import CustomUserCreationForm
from apps.accounts.serializers import UserSerializer
from apps.accounts.authentication import MobileTokenAuthentication


class MobileAuthThrottle(AnonRateThrottle):
    rate = '10/minute'


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)


def token_response(user, request):
    token, _ = Token.objects.get_or_create(user=user)
    if token.created + settings.MOBILE_TOKEN_LIFETIME <= timezone.now():
        token.delete()
        token = Token.objects.create(user=user)
    return {
        'access': token.key,
        'token_type': 'Token',
        'expires_at': token.created + settings.MOBILE_TOKEN_LIFETIME,
        'user': UserSerializer(user, context={'request': request}).data,
    }


class MobileLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [MobileAuthThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        account = get_user_model().objects.filter(email__iexact=data['email']).first()
        user = authenticate(
            request=request,
            email=account.email if account else data['email'],
            password=data['password'],
        )
        if user is None:
            return Response({'detail': 'The email or password is incorrect.'}, status=status.HTTP_401_UNAUTHORIZED)
        return Response(token_response(user, request))


class MobileRegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [MobileAuthThrottle]

    def post(self, request):
        form = CustomUserCreationForm(request.data)
        if not form.is_valid():
            raise ValidationError(dict(form.errors))
        user = form.save()
        return Response(token_response(user, request), status=status.HTTP_201_CREATED)


class MobileLogoutView(APIView):
    authentication_classes = [MobileTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
