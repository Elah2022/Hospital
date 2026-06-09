from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from audit.services import log_activity
from departments.models import (
    Department,
    DepartmentPatientStay,
    DepartmentPermissionCode,
    DepartmentRolePermission,
    DepartmentRolePolicy,
    DepartmentRoom,
    DepartmentStaffAssignment,
    DepartmentStaffShift,
    DepartmentUnit,
    DepartmentUnitRoomRequirement,
    DepartmentUnitStaffRequirement,
    UnitPost,
)
from departments.serializers import (
    DepartmentPatientStaySerializer,
    DepartmentRolePermissionSerializer,
    DepartmentRolePolicySerializer,
    DepartmentRoomSerializer,
    DepartmentSerializer,
    DepartmentStaffAssignmentSerializer,
    DepartmentStaffShiftSerializer,
    DepartmentUnitRoomRequirementSerializer,
    DepartmentUnitSerializer,
    DepartmentUnitStaffRequirementSerializer,
    UnitPostSerializer,
)
from users.models import UserRole
from users.permissions import IsAdmin, IsAdminOrAdministrative, IsClinicalOrAdministrative


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.select_related("head_doctor", "head_doctor__user").all().order_by("name")
    serializer_class = DepartmentSerializer
    filterset_fields = ("is_active", "care_model", "stay_model", "code")
    search_fields = ("name", "code")
    ordering_fields = ("name", "max_capacity", "created_at")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "activate", "deactivate"):
            return [IsAdminOrAdministrative()]
        if self.action == "destroy":
            return [IsAdmin()]
        return [IsClinicalOrAdministrative()]

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        department = self.get_object()
        department.is_active = True
        department.save()
        log_activity(
            user=request.user,
            action="ACTIVATE_DEPARTMENT",
            entity_type="Department",
            entity_id=department.id,
            details={"code": department.code},
            request=request,
        )
        return Response(self.get_serializer(department).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        department = self.get_object()
        department.is_active = False
        department.save()
        log_activity(
            user=request.user,
            action="DEACTIVATE_DEPARTMENT",
            entity_type="Department",
            entity_id=department.id,
            details={"code": department.code},
            request=request,
        )
        return Response(self.get_serializer(department).data)

    @action(detail=True, methods=["get"])
    def occupancy(self, request, pk=None):
        department = self.get_object()
        room_stats = (
            department.rooms.values("room_type")
            .annotate(total_rooms=Count("id"), active_rooms=Count("id", filter=Q(is_active=True)))
            .order_by("room_type")
        )
        return Response(
            {
                "department": department.name,
                "max_capacity": department.max_capacity,
                "current_occupancy": department.current_occupancy,
                "occupancy_percent": department.occupancy_percent,
                "is_over_capacity": department.is_over_capacity,
                "rooms": list(room_stats),
            }
        )

    @action(detail=True, methods=["get"])
    def allowed_roles(self, request, pk=None):
        department = self.get_object()
        policies = DepartmentRolePolicy.objects.filter(department=department, is_active=True)
        data = [{"code": policy.role_code, "label": UserRole(policy.role_code).label} for policy in policies]
        return Response(data)

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"detail": "No se permite eliminar departamentos. Usa activacion/desactivacion."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class DepartmentRoomViewSet(viewsets.ModelViewSet):
    queryset = DepartmentRoom.objects.select_related("department").all().order_by("department__name", "name")
    serializer_class = DepartmentRoomSerializer
    filterset_fields = ("department", "room_type", "is_active")
    search_fields = ("name", "department__name")
    ordering_fields = ("department__name", "name", "bed_capacity")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminOrAdministrative()]
        return [IsClinicalOrAdministrative()]


class DepartmentUnitViewSet(viewsets.ModelViewSet):
    queryset = DepartmentUnit.objects.select_related("department").all()
    serializer_class = DepartmentUnitSerializer
    filterset_fields = ("department", "unit_type", "is_active")
    search_fields = ("name", "department__name")
    ordering_fields = ("name", "created_at")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminOrAdministrative()]
        return [IsClinicalOrAdministrative()]

    def get_queryset(self):
        queryset = super().get_queryset()
        department_code = self.request.query_params.get("department__code")
        if department_code:
            queryset = queryset.filter(department__code=department_code)
        return queryset

    @action(detail=True, methods=["get"])
    def coverage(self, request, pk=None):
        unit = self.get_object()
        return Response({"unit": unit.name, "coverage": unit.coverage_status()})


class DepartmentUnitRoomRequirementViewSet(viewsets.ModelViewSet):
    queryset = DepartmentUnitRoomRequirement.objects.select_related("unit", "unit__department").all()
    serializer_class = DepartmentUnitRoomRequirementSerializer
    filterset_fields = ("unit", "room_type", "is_required")
    search_fields = ("unit__name", "unit__department__name")
    ordering_fields = ("created_at",)

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminOrAdministrative()]
        return [IsClinicalOrAdministrative()]


class DepartmentUnitStaffRequirementViewSet(viewsets.ModelViewSet):
    queryset = DepartmentUnitStaffRequirement.objects.select_related("unit", "unit__department").all()
    serializer_class = DepartmentUnitStaffRequirementSerializer
    filterset_fields = ("unit", "staff_type", "shift_block", "is_required")
    search_fields = ("unit__name", "unit__department__name")
    ordering_fields = ("created_at",)

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminOrAdministrative()]
        return [IsClinicalOrAdministrative()]


class DepartmentStaffAssignmentViewSet(viewsets.ModelViewSet):
    queryset = DepartmentStaffAssignment.objects.select_related("department", "staff", "staff__user").all()
    serializer_class = DepartmentStaffAssignmentSerializer
    filterset_fields = ("department", "staff", "is_active", "is_primary")
    search_fields = ("department__name", "staff__user__username", "role_title")
    ordering_fields = ("starts_at", "ends_at", "created_at")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdmin()]
        return [IsClinicalOrAdministrative()]


class DepartmentPatientStayViewSet(viewsets.ModelViewSet):
    queryset = DepartmentPatientStay.objects.select_related(
        "patient",
        "department",
        "room",
        "assigned_doctor",
        "assigned_doctor__user",
        "admitted_by",
    ).all()
    serializer_class = DepartmentPatientStaySerializer
    filterset_fields = ("department", "patient", "is_active")
    search_fields = ("patient__first_name", "patient__last_name", "department__name")
    ordering_fields = ("started_at", "ended_at", "created_at")

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAdmin()]
        return [IsClinicalOrAdministrative()]

    def perform_create(self, serializer):
        instance = serializer.save(admitted_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_DEPARTMENT_STAY",
            entity_type="DepartmentPatientStay",
            entity_id=instance.id,
            details={"department": instance.department.code, "patient_id": instance.patient_id},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_DEPARTMENT_STAY",
            entity_type="DepartmentPatientStay",
            entity_id=instance.id,
            details={"department": instance.department.code, "patient_id": instance.patient_id},
            request=self.request,
        )

    @action(detail=True, methods=["post"])
    def discharge(self, request, pk=None):
        stay = self.get_object()
        if not stay.is_active:
            return Response({"detail": "La estancia ya esta cerrada."}, status=status.HTTP_400_BAD_REQUEST)
        stay.ended_at = timezone.now()
        stay.is_active = False
        stay.save()
        log_activity(
            user=request.user,
            action="DISCHARGE_DEPARTMENT_STAY",
            entity_type="DepartmentPatientStay",
            entity_id=stay.id,
            details={"department": stay.department.code, "patient_id": stay.patient_id},
            request=request,
        )
        return Response(self.get_serializer(stay).data)


class DepartmentRolePolicyViewSet(viewsets.ModelViewSet):
    queryset = DepartmentRolePolicy.objects.select_related("department").all()
    serializer_class = DepartmentRolePolicySerializer
    filterset_fields = ("department", "role_code", "is_active")
    search_fields = ("department__name", "role_code")
    ordering_fields = ("created_at",)

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdmin()]
        return [IsClinicalOrAdministrative()]


class DepartmentRolePermissionViewSet(viewsets.ModelViewSet):
    queryset = DepartmentRolePermission.objects.select_related("department").all()
    serializer_class = DepartmentRolePermissionSerializer
    filterset_fields = ("department", "role_code", "permission_code", "is_allowed")
    search_fields = ("department__name", "role_code", "permission_code")
    ordering_fields = ("created_at",)

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdmin()]
        return [IsClinicalOrAdministrative()]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class DepartmentStaffShiftViewSet(viewsets.ModelViewSet):
    queryset = DepartmentStaffShift.objects.select_related("department", "unit", "staff", "staff__user", "room").all()
    serializer_class = DepartmentStaffShiftSerializer
    filterset_fields = ("department", "unit", "staff", "status", "room", "shift_block")
    search_fields = ("staff__user__username", "department__name", "room__name")
    ordering_fields = ("starts_at", "ends_at", "created_at")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdmin()]
        return [IsClinicalOrAdministrative()]


class UnitPostViewSet(viewsets.ModelViewSet):
    """API endpoint para puestos de unidad (URPA, Preoperatorio, etc.)"""
    queryset = UnitPost.objects.select_related(
        "unit", "unit__department", "assigned_nurse", "assigned_nurse__user",
        "current_patient", "current_surgery"
    ).all()
    serializer_class = UnitPostSerializer
    filterset_fields = ("unit", "unit__department", "status", "is_active", "assigned_nurse")
    search_fields = ("code", "name", "unit__name")
    ordering_fields = ("code", "created_at")
    ordering = ("unit", "code")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminOrAdministrative()]
        return [IsClinicalOrAdministrative()]

    @action(detail=False, methods=["get"])
    def available(self, request):
        """Get available posts for a unit"""
        unit_id = request.query_params.get("unit")
        if not unit_id:
            return Response({"error": "Se requiere el parametro 'unit'"}, status=400)

        posts = self.queryset.filter(
            unit_id=unit_id,
            status="AVAILABLE",
            is_active=True
        )
        return Response(UnitPostSerializer(posts, many=True).data)

    @action(detail=True, methods=["post"])
    def occupy(self, request, pk=None):
        """Occupy a post with a patient"""
        post = self.get_object()
        patient_id = request.data.get("patient_id")
        surgery_id = request.data.get("surgery_id")

        if not patient_id:
            return Response({"error": "Se requiere patient_id"}, status=400)

        from patients.models import Patient
        from surgery.models import Surgery

        try:
            patient = Patient.objects.get(pk=patient_id)
        except Patient.DoesNotExist:
            return Response({"error": "Paciente no encontrado"}, status=404)

        surgery = None
        if surgery_id:
            try:
                surgery = Surgery.objects.get(pk=surgery_id)
            except Surgery.DoesNotExist:
                pass

        post.occupy(patient, surgery)
        return Response(UnitPostSerializer(post).data)

    @action(detail=True, methods=["post"])
    def release(self, request, pk=None):
        """Release a post"""
        post = self.get_object()
        post.release()
        return Response(UnitPostSerializer(post).data)

    @action(detail=True, methods=["post"])
    def assign_nurse(self, request, pk=None):
        """Assign a nurse to a post"""
        post = self.get_object()
        nurse_id = request.data.get("nurse_id")

        if nurse_id:
            from staff.models import MedicalStaff
            try:
                nurse = MedicalStaff.objects.get(pk=nurse_id)
                post.assigned_nurse = nurse
                post.save()
            except MedicalStaff.DoesNotExist:
                return Response({"error": "Enfermera no encontrada"}, status=404)
            except Exception as e:
                return Response({"error": str(e)}, status=400)
        else:
            post.assigned_nurse = None
            post.save()

        return Response(UnitPostSerializer(post).data)


class DepartmentPermissionCatalogViewSet(viewsets.ViewSet):
    permission_classes = (IsClinicalOrAdministrative,)

    def list(self, request):
        data = [{"code": item.value, "label": item.label} for item in DepartmentPermissionCode]
        return Response(data)
