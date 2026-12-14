"""Authentication and profile serializers."""

from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from accounts.models import MOBILE_VALIDATOR, PasswordResetToken, User
from core.constants import Role
from core.utils import normalise_text


class UserSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    department_code = serializers.CharField(source="department.code", read_only=True, default=None)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    departments = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    department_names = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "full_name",
            "mobile",
            "role",
            "role_label",
            "address",
            "city",
            "ward",
            "department",
            "department_name",
            "department_code",
            "departments",
            "department_names",
            "officer_id",
            "designation",
            "contact_phone",
            "is_active",
            "date_joined",
            "last_login",
        )
        read_only_fields = fields

    def get_department_names(self, obj) -> list[str]:
        names = {department.name for department in obj.departments.all()}
        if obj.department_id and obj.department:
            names.add(obj.department.name)
        return sorted(names)


class CivicTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Adds role claims so the frontend can gate portals without an extra call."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["email"] = user.email
        token["name"] = user.display_name
        token["department_id"] = user.department_id
        token["department_ids"] = user.scoped_department_ids()
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class _RoleScopedLoginMixin:
    """Shared validation for the two separate login portals."""

    allowed_roles: tuple[str, ...] = ()

    def validate(self, attrs):
        request = self.context.get("request")
        email = (attrs.get("email") or "").lower().strip()
        password = attrs.get("password") or ""
        existing = User.objects.filter(email=email).first()
        if existing is not None and not existing.is_active:
            raise serializers.ValidationError(
                {"detail": "This account is inactive. Contact your department administrator."}
            )
        user = authenticate(request=request, username=email, password=password)
        if user is None:
            raise serializers.ValidationError(
                {"detail": "Incorrect email or password. Please try again."}
            )
        if user.role not in self.allowed_roles:
            raise serializers.ValidationError(
                {"detail": "This portal is not available for your account type."}
            )
        self.user = user
        refresh = self.get_token(user)
        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "user": UserSerializer(user).data,
        }

    def get_token(self, user):
        return CivicTokenObtainPairSerializer.get_token(user)


class CitizenLoginSerializer(_RoleScopedLoginMixin, serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    allowed_roles = (Role.CITIZEN,)


class OfficerLoginSerializer(_RoleScopedLoginMixin, serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    allowed_roles = (Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN)


class CitizenRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = (
            "full_name",
            "email",
            "mobile",
            "password",
            "password_confirm",
            "address",
            "city",
            "ward",
        )

    def validate_email(self, value):
        email = value.lower().strip()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate_full_name(self, value):
        cleaned = normalise_text(value)
        if len(cleaned) < 3:
            raise serializers.ValidationError("Enter your full name (at least 3 characters).")
        return cleaned

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        try:
            validate_password(attrs["password"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data):
        with transaction.atomic():
            return User.objects.create_citizen(
                email=validated_data["email"],
                password=validated_data["password"],
                full_name=validated_data["full_name"],
                mobile=validated_data.get("mobile", ""),
                address=validated_data.get("address", ""),
                city=validated_data.get("city", ""),
                ward=validated_data.get("ward", ""),
            )


def generate_officer_id(role: str) -> str:
    """Sequential, human-readable government staff identifier (e.g. OFC-0007)."""
    prefix = {"OFFICER": "OFC", "DEPARTMENT_ADMIN": "DADM", "SUPER_ADMIN": "SADM"}.get(role, "OFC")
    last = (
        User.objects.filter(officer_id__startswith=f"{prefix}-")
        .order_by("-id")
        .values_list("officer_id", flat=True)
        .first()
    )
    serial = 1
    if last:
        try:
            serial = int(last.split("-")[1]) + 1
        except (IndexError, ValueError):
            serial = User.objects.filter(officer_id__startswith=f"{prefix}-").count() + 1
    candidate = f"{prefix}-{serial:04d}"
    while User.objects.filter(officer_id=candidate).exists():
        serial += 1
        candidate = f"{prefix}-{serial:04d}"
    return candidate


class OfficerCreateSerializer(serializers.ModelSerializer):
    """Only a Super Admin may call this serializer (enforced in the view)."""

    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(
        choices=[Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN], default=Role.OFFICER
    )

    class Meta:
        model = User
        fields = (
            "full_name",
            "email",
            "password",
            "department",
            "departments",
            "designation",
            "contact_phone",
            "officer_id",
            "role",
            "is_active",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from departments.models import Department

        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        self.fields["departments"].queryset = Department.objects.filter(is_active=True)

    def validate_email(self, value):
        email = value.lower().strip()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        role = attrs.get("role", Role.OFFICER)
        if role != Role.SUPER_ADMIN and not attrs.get("department"):
            raise serializers.ValidationError(
                {"department": "A department is required for officer and department admin accounts."}
            )
        if role == Role.SUPER_ADMIN:
            attrs["department"] = None
            attrs["departments"] = []
        if not attrs.get("officer_id"):
            attrs["officer_id"] = self._generate_officer_id(role)
        return attrs

    @staticmethod
    def _generate_officer_id(role: str) -> str:
        return generate_officer_id(role)

    def create(self, validated_data):
        password = validated_data.pop("password")
        extra_departments = validated_data.pop("departments", [])
        validated_data["email"] = validated_data["email"].lower().strip()
        with transaction.atomic():
            user = User(**validated_data)
            user.set_password(password)
            user.full_clean(exclude=["password"])
            user.save()
            user.departments.set({*extra_departments, *([user.department] if user.department else [])})
        return user



class OfficerRegistrationSerializer(serializers.Serializer):
    """Self-service government profile creation.

    Anyone may create a plain OFFICER account for a real department. Administrative
    roles (department admin / super admin) can never be self-granted: they stay with
    the Super Admin. The account is active immediately so the officer can sign in
    and start working, and every registration is written to the audit trail.
    """

    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    mobile = serializers.CharField(max_length=20, required=False, allow_blank=True, validators=[MOBILE_VALIDATOR])
    department = serializers.IntegerField()
    departments = serializers.ListField(child=serializers.IntegerField(), required=False, allow_empty=True)
    designation = serializers.CharField(max_length=120, min_length=2)
    contact_phone = serializers.CharField(max_length=20, required=False, allow_blank=True, validators=[MOBILE_VALIDATOR])
    password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)
    password_confirm = serializers.CharField(write_only=True)

    def validate_email(self, value):
        email = value.lower().strip()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("An account with this email already exists. Sign in instead.")
        return email

    def validate_full_name(self, value):
        cleaned = normalise_text(value)
        if len(cleaned) < 3:
            raise serializers.ValidationError("Enter your full name (at least 3 characters).")
        return cleaned

    def validate_designation(self, value):
        cleaned = normalise_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError("Enter your designation, for example Field Officer.")
        return cleaned

    def validate_department(self, value):
        from departments.models import Department

        department = Department.objects.filter(pk=value, is_active=True).first()
        if department is None:
            raise serializers.ValidationError("Choose an active government department.")
        return department

    def validate_departments(self, value):
        from departments.models import Department

        unique_ids = list(dict.fromkeys(value))
        departments = list(Department.objects.filter(pk__in=unique_ids, is_active=True))
        if len(departments) != len(unique_ids):
            raise serializers.ValidationError("Choose active government departments only.")
        return departments

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        candidate = User(email=attrs["email"], full_name=attrs["full_name"], role=Role.OFFICER)
        try:
            validate_password(attrs["password"], candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        extra_departments = validated_data.pop("departments", [])
        with transaction.atomic():
            officer = User.objects.create_officer(
                password=password,
                officer_id=generate_officer_id(Role.OFFICER),
                **validated_data,
            )
            officer.departments.set({*extra_departments, *([officer.department] if officer.department else [])})
        return officer


class ProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("full_name", "mobile", "address", "city", "ward", "designation", "contact_phone")

    def validate_full_name(self, value):
        cleaned = normalise_text(value)
        if len(cleaned) < 3:
            raise serializers.ValidationError("Enter your full name (at least 3 characters).")
        return cleaned


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Your current password is incorrect.")
        return value

    def validate_new_password(self, value):
        try:
            validate_password(value, self.context["request"].user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        return user


class PasswordForgotSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def get_user(self):
        return User.objects.filter(email=self.validated_data["email"].lower().strip(), is_active=True).first()


class PasswordResetSerializer(serializers.Serializer):
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        token_hash = PasswordResetToken.hash_token(attrs["token"])
        record = PasswordResetToken.objects.select_related("user").filter(token_hash=token_hash).first()
        if not record or not record.is_valid:
            raise serializers.ValidationError(
                {"token": "This reset link is invalid or has expired. Request a new one."}
            )
        try:
            validate_password(attrs["new_password"], record.user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)}) from exc
        attrs["record"] = record
        return attrs

    def save(self, **kwargs):
        from django.utils import timezone

        record = self.validated_data["record"]
        user = record.user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        record.used_at = timezone.now()
        record.save(update_fields=["used_at"])
        return user
