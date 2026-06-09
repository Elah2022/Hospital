from rest_framework.routers import DefaultRouter

from departments.views import (
    DepartmentPatientStayViewSet,
    DepartmentPermissionCatalogViewSet,
    DepartmentRolePermissionViewSet,
    DepartmentRolePolicyViewSet,
    DepartmentRoomViewSet,
    DepartmentStaffAssignmentViewSet,
    DepartmentStaffShiftViewSet,
    DepartmentUnitRoomRequirementViewSet,
    DepartmentUnitStaffRequirementViewSet,
    DepartmentUnitViewSet,
    DepartmentViewSet,
    UnitPostViewSet,
)

router = DefaultRouter()
router.register("core", DepartmentViewSet, basename="departments")
router.register("rooms", DepartmentRoomViewSet, basename="department-rooms")
router.register("units", DepartmentUnitViewSet, basename="department-units")
router.register("unit-room-requirements", DepartmentUnitRoomRequirementViewSet, basename="department-unit-rooms")
router.register("unit-staff-requirements", DepartmentUnitStaffRequirementViewSet, basename="department-unit-staff")
router.register("staff-assignments", DepartmentStaffAssignmentViewSet, basename="department-staff-assignments")
router.register("patient-stays", DepartmentPatientStayViewSet, basename="department-patient-stays")
router.register("role-policies", DepartmentRolePolicyViewSet, basename="department-role-policies")
router.register("role-permissions", DepartmentRolePermissionViewSet, basename="department-role-permissions")
router.register("staff-shifts", DepartmentStaffShiftViewSet, basename="department-staff-shifts")
router.register("permissions-catalog", DepartmentPermissionCatalogViewSet, basename="department-permission-catalog")
router.register("posts", UnitPostViewSet, basename="unit-posts")

urlpatterns = router.urls
