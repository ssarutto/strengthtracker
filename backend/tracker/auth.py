import hashlib
import hmac
import secrets
from datetime import timedelta
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.conf import settings
from django.utils import timezone
from django.contrib.auth.validators import UnicodeUsernameValidator
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.utils import get_md5_hash_password
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from .models import User
from .serializers import ProfileSerializer

def recovery_key(user):
    key = secrets.token_urlsafe(32)
    user.recovery_digest = hashlib.sha256(key.encode()).hexdigest()
    user.save(update_fields=["recovery_digest"])
    return key

def tokens(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh), "user": ProfileSerializer(user).data}

def check_password(value, user):
    try:
        validate_password(value, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": exc.messages})

class CredentialsSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    password = serializers.CharField(min_length=1, max_length=256, trim_whitespace=False)

class SafeRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        refresh = RefreshToken(attrs["refresh"])
        user = User.objects.filter(pk=refresh.get("user_id"), is_active=True).first()
        if not user or refresh.get("hash_password") != get_md5_hash_password(user.password):
            raise InvalidToken("Session expired. Sign in again.")
        return super().validate(attrs)

class AuthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
    serializer_class = CredentialsSerializer
    action = "login"

    def post(self, request):
        if self.action == "register" and not settings.REGISTRATION_OPEN:
            return Response({"detail": "Registration is closed while this site is under review."}, status=403)
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"].strip().lower()
        password = serializer.validated_data["password"]
        if self.action == "register":
            with transaction.atomic():
                if User.objects.filter(username__iexact=username).exists():
                    raise serializers.ValidationError({"username": "This username is unavailable."})
                user = User(username=username)
                check_password(password, user)
                user.set_password(password)
                user.save()
                key = recovery_key(user)
            return Response(tokens(user) | {"recovery_key": key}, status=status.HTTP_201_CREATED)
        success = False
        with transaction.atomic():
            user = User.objects.select_for_update().filter(username__iexact=username).first()
            now = timezone.now()
            locked = user and user.locked_until and user.locked_until > now
            if user and user.is_active and not locked:
                if self.action == "recover":
                    supplied = str(request.data.get("recovery_key", ""))[:256]
                    success = bool(user.recovery_digest) and hmac.compare_digest(user.recovery_digest, hashlib.sha256(supplied.encode()).hexdigest())
                    if success:
                        check_password(password, user)
                        user.set_password(password)
                        user.save(update_fields=["password"])
                else:
                    success = user.check_password(password)
                if success:
                    user.failed_logins, user.locked_until = 0, None
                else:
                    user.failed_logins += 1
                    if user.failed_logins >= 5:
                        user.locked_until = now + timedelta(minutes=15)
                        user.failed_logins = 0
                user.save(update_fields=["failed_logins", "locked_until"])
            elif not user:
                make_password(password)  # reduce trivial account-existence timing differences
        if not success:
            return Response({"detail": "Invalid credentials, recovery key, or temporarily locked account."}, status=401)
        result = tokens(user)
        if self.action == "recover":
            result["recovery_key"] = recovery_key(user)
        return Response(result)

class LogoutView(APIView):
    def post(self, request):
        try:
            token = RefreshToken(request.data.get("refresh", ""))
            if str(token.get("user_id")) != str(request.user.pk):
                raise InvalidToken("Token belongs to another account.")
            token.blacklist()
        except TokenError:
            pass  # already expired/revoked; logout is idempotent
        return Response(status=204)

class RecoveryKeyView(APIView):
    def post(self, request):
        if not request.user.check_password(str(request.data.get("password", ""))):
            raise serializers.ValidationError({"detail": "Confirm your current password."})
        return Response({"recovery_key": recovery_key(request.user)})
