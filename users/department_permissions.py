from departments.models import DepartmentRolePermission


def has_department_permission(*, department_id: int, role_code: str, permission_code: str) -> bool:
    return DepartmentRolePermission.objects.filter(
        department_id=department_id,
        role_code=role_code,
        permission_code=permission_code,
        is_allowed=True,
    ).exists()
