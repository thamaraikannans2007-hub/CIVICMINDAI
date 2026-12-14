"""Role-based permission classes used by every government endpoint."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from core.constants import Role

GOVERNMENT_ROLES = (Role.OFFICER, Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN)
ADMIN_ROLES = (Role.DEPARTMENT_ADMIN, Role.SUPER_ADMIN)


class IsCitizen(BasePermission):
    message = "Only citizen accounts may access this resource."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == Role.CITIZEN)


class IsGovernmentStaff(BasePermission):
    message = "A government officer account is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in GOVERNMENT_ROLES)


class IsOfficerOrAbove(IsGovernmentStaff):
    pass


class IsDepartmentAdmin(BasePermission):
    message = "Department administrator privileges are required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in ADMIN_ROLES)


class IsSuperAdmin(BasePermission):
    message = "Super Admin privileges are required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == Role.SUPER_ADMIN)


class IsOwnerOrGovernmentStaff(BasePermission):
    """Object level rule: citizens see their own records, staff see their scope."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.role == Role.SUPER_ADMIN:
            return True
        if user.role in ADMIN_ROLES:
            department_id = getattr(obj, "department_id", None)
            return user.can_access_department(department_id)
        if user.role == Role.OFFICER:
            department_id = getattr(obj, "department_id", None)
            officer_id = getattr(obj, "assigned_officer_id", None)
            return officer_id == user.id or user.can_access_department(department_id)
        owner_id = getattr(obj, "citizen_id", None) or getattr(obj, "recipient_id", None)
        return owner_id == user.id


class ReadOnlyOrSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and request.user.is_authenticated and request.user.role == Role.SUPER_ADMIN)
