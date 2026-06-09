from rest_framework.permissions import BasePermission

from users.models import UserRole
from users.department_permissions import has_department_permission


class RolePermission(BasePermission):
    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        # Allow superusers and staff (Django admin users) to access all APIs
        if user.is_superuser or user.is_staff:
            return True
        if hasattr(user, "has_any_role"):
            return user.has_any_role(*self.allowed_roles)
        return getattr(user, "role", None) in self.allowed_roles


class IsAdmin(RolePermission):
    allowed_roles = (UserRole.ADMIN,)


class IsDoctor(RolePermission):
    allowed_roles = (UserRole.DOCTOR,)


class IsReception(RolePermission):
    allowed_roles = (UserRole.RECEPTION,)


class IsAdminOrDoctor(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.DOCTOR)


class IsAdminOrReception(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.RECEPTION)


class IsAdminDoctorOrReception(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.DOCTOR, UserRole.RECEPTION)


class IsNurseOrReception(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.NURSE, UserRole.RECEPTION)


class IsEmergencyDoctor(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.EMERGENCY_DOCTOR, UserRole.DOCTOR)


class IsPharmacistOrAdministrative(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.PHARMACIST, UserRole.ADMINISTRATIVE)


class IsAdminOrAdministrative(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.ADMINISTRATIVE)


class IsTechnician(RolePermission):
    allowed_roles = (UserRole.ADMIN, UserRole.TECHNICIAN)


class IsClinicalOrAdministrative(RolePermission):
    allowed_roles = (
        UserRole.ADMIN,
        UserRole.DOCTOR,
        UserRole.EMERGENCY_DOCTOR,
        UserRole.NURSE,
        UserRole.PHARMACIST,
        UserRole.RECEPTION,
        UserRole.ADMINISTRATIVE,
    )


class DepartmentPermissionRequired(BasePermission):
    permission_code: str | None = None

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True

        permission_code = getattr(view, "required_department_permission", None) or self.permission_code
        if not permission_code:
            return True

        department_id = None
        if hasattr(view, "get_department_id"):
            department_id = view.get_department_id(request)
        if not department_id:
            return False

        return has_department_permission(
            department_id=department_id,
            role_code=user.role,
            permission_code=permission_code,
        )
