"""Authentication views: two separate portals sharing one hardened token flow."""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import PasswordResetToken
from accounts.serializers import (
    CitizenLoginSerializer,
    CitizenRegistrationSerializer,
    OfficerCreateSerializer,
    OfficerLoginSerializer,
    OfficerRegistrationSerializer,
    PasswordChangeSerializer,
    PasswordForgotSerializer,
    PasswordResetSerializer,
    ProfileUpdateSerializer,
    UserSerializer,
)
from audit_logs.services import record_audit
from core.constants import Role
from core.permissions import IsSuperAdmin
from core.responses import created, error, ok
from core.utils import client_ip

logger = logging.getLogger("civicmind.auth")


class _LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"
    serializer_class = None

    def post(self, request):
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.user
        user.last_login_ip = client_ip(request) or None
        user.save(update_fields=["last_login_ip"])
        record_audit(request, "LOGIN", user=user, metadata={"portal": self.portal})
        logger.info("Login success portal=%s user=%s", self.portal, user.email)
        return ok(serializer.validated_data)


class CitizenLoginView(_LoginView):
    serializer_class = CitizenLoginSerializer
    portal = "citizen"


class OfficerLoginView(_LoginView):
    serializer_class = OfficerLoginSerializer
    portal = "officer"


class CitizenRegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = CitizenRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        record_audit(request, "CITIZEN_REGISTERED", user=user)
        refresh = RefreshToken.for_user(user)
        payload = {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "user": UserSerializer(user).data,
        }
        return created(payload)


class OfficerCreateView(APIView):
    """Officer registration happens only through authorised administration."""

    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request):
        serializer = OfficerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        officer = serializer.save()
        record_audit(
            request,
            "OFFICER_CREATED",
            entity_type="User",
            entity_id=officer.id,
            metadata={"role": officer.role, "department": officer.department_id},
        )
        return created(UserSerializer(officer).data)


class OfficerRegisterOptionsView(APIView):
    """Public reference data for the government self-registration form."""

    permission_classes = [AllowAny]

    def get(self, request):
        from departments.models import Department

        departments = Department.objects.filter(is_active=True).order_by("name").values("id", "code", "name")
        return ok(
            {
                "self_registration_enabled": settings.ALLOW_OFFICER_SELF_REGISTRATION,
                "departments": list(departments),
            }
        )


class OfficerRegisterView(APIView):
    """Self-service creation of a government profile (plain OFFICER role only).

    Anyone can create an officer account for a real department and sign in to the
    government portal immediately. Administrative roles are never self-granted.
    """

    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        if not settings.ALLOW_OFFICER_SELF_REGISTRATION:
            return error(
                "Government self-registration is closed. Ask your Super Admin to create your account.",
                code="registration_disabled",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        serializer = OfficerRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        officer = serializer.save()
        record_audit(
            request,
            "OFFICER_SELF_REGISTERED",
            user=officer,
            entity_type="User",
            entity_id=officer.id,
            metadata={"role": officer.role, "department": officer.department_id},
        )
        logger.info(
            "Government self-registration user=%s department=%s", officer.email, officer.department_id
        )
        refresh = RefreshToken.for_user(officer)
        return created(
            {
                "refresh": str(refresh),
                "access": str(refresh.access_token),
                "user": UserSerializer(officer).data,
            }
        )


class RefreshTokenView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        raw = request.data.get("refresh")
        if not raw:
            return error("A refresh token is required.", code="validation_error")
        try:
            token = RefreshToken(raw)
        except TokenError:
            return error(
                "Your session has expired. Please sign in again.",
                code="authentication_error",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if not token.get("user_id"):
            return error("Invalid refresh token.", code="authentication_error", status_code=401)
        return ok({"access": str(token.access_token), "refresh": str(token)})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        raw = request.data.get("refresh")
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                logger.info("Logout with expired token for user=%s", request.user.email)
        record_audit(request, "LOGOUT", user=request.user)
        return ok({"detail": "Signed out successfully."})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return ok(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(request, "PROFILE_UPDATED", entity_type="User", entity_id=request.user.id)
        return ok(UserSerializer(request.user).data)


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "auth"

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(request, "PASSWORD_CHANGED", user=request.user)
        return ok({"detail": "Password updated successfully."})


class PasswordForgotView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = PasswordForgotSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.get_user()
        if user:
            raw_token, _record = PasswordResetToken.issue(user, ip=client_ip(request) or None)
            reset_url = f"{settings.FRONTEND_BASE_URL}/reset-password?token={raw_token}"
            send_mail(
                subject="Civic Mind AI password reset",
                message=(
                    f"Hello {user.display_name},\n\n"
                    f"Use the link below to reset your Civic Mind AI password. "
                    f"It expires in 60 minutes.\n\n{reset_url}\n\n"
                    "If you did not request this, you can ignore this email."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
            logger.info("Password reset requested for %s", user.email)
        # Never reveal whether the address exists.
        return ok(
            {
                "detail": "If an account exists for that email, a password reset link has been sent.",
                "reset_url": None if user is None else f"{settings.FRONTEND_BASE_URL}/reset-password?token=<sent-by-email>",
            }
        )


class PasswordResetView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            user = serializer.save()
        record_audit(request, "PASSWORD_RESET", user=user)
        return ok({"detail": "Your password has been reset. You can sign in now."})


class RolesView(APIView):
    """Reference data for role-aware UI rendering."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return ok(
            {
                "roles": [{"value": value, "label": label} for value, label in Role.choices],
                "current": request.user.role,
            }
        )
