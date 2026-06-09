from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from audit.services import log_activity
from staff.models import JobPosition, MedicalStaff, Specialty
from staff.serializers import (
    EmployeeOnboardingSerializer,
    EmployeePreOnboardingSerializer,
    JobPositionSerializer,
    MedicalStaffSerializer,
    ProvisionUserSerializer,
    SpecialtySerializer,
)
from users.permissions import IsAdmin, IsAdminDoctorOrReception


class MedicalStaffViewSet(viewsets.ModelViewSet):
    queryset = MedicalStaff.objects.select_related("user").all().order_by("-created_at")
    serializer_class = MedicalStaffSerializer
    filterset_fields = ("staff_type", "specialty", "employment_status", "contract_type", "is_active", "job_position")
    search_fields = (
        "user__username",
        "user__first_name",
        "user__last_name",
        "first_name",
        "last_name",
        "document_id",
        "license_number",
        "job_title",
    )
    ordering_fields = ("created_at", "staff_type", "specialty", "hire_date")

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAdminDoctorOrReception()]
        return [IsAdmin()]

    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_MEDICAL_STAFF",
            entity_type="MedicalStaff",
            entity_id=instance.id,
            details={"user_id": instance.user_id, "job_title": instance.job_title},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_MEDICAL_STAFF",
            entity_type="MedicalStaff",
            entity_id=instance.id,
            details={"user_id": instance.user_id, "job_title": instance.job_title},
            request=self.request,
        )

    @action(detail=False, methods=["post"], url_path="onboard")
    def onboard(self, request):
        serializer = EmployeeOnboardingSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            result = serializer.save()
        log_activity(
            user=request.user,
            action="ONBOARD_EMPLOYEE",
            entity_type="MedicalStaff",
            entity_id=result["staff_id"],
            details={
                "user_id": result["user_id"],
                "job_position_id": result["job_position_id"],
                "department_id": result["department_id"],
            },
            request=request,
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="pre-onboard")
    def pre_onboard(self, request):
        serializer = EmployeePreOnboardingSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            result = serializer.save()
        log_activity(
            user=request.user,
            action="PRE_ONBOARD_EMPLOYEE",
            entity_type="MedicalStaff",
            entity_id=result["staff_id"],
            details={
                "job_position_id": result["job_position_id"],
                "department_id": result["department_id"],
            },
            request=request,
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="provision-user")
    def provision_user(self, request, pk=None):
        staff = self.get_object()
        serializer = ProvisionUserSerializer(data=request.data, context={"request": request, "staff": staff})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            result = serializer.save()
        log_activity(
            user=request.user,
            action="PROVISION_USER_FOR_STAFF",
            entity_type="MedicalStaff",
            entity_id=staff.id,
            details={"user_id": result["user_id"], "role": result["role"]},
            request=request,
        )
        return Response(result, status=status.HTTP_201_CREATED)


class JobPositionViewSet(viewsets.ModelViewSet):
    queryset = JobPosition.objects.select_related("department").all().order_by("department__name", "title")
    serializer_class = JobPositionSerializer
    filterset_fields = ("department", "role_code", "staff_type", "is_active", "is_open")
    search_fields = ("title", "department__name")
    ordering_fields = ("created_at", "title")

    def get_permissions(self):
        return [IsAdmin()]

    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_JOB_POSITION",
            entity_type="JobPosition",
            entity_id=instance.id,
            details={"title": instance.title, "department_id": instance.department_id},
            request=self.request,
        )

    @action(detail=True, methods=["get"])
    def availability(self, request, pk=None):
        position = self.get_object()
        return Response(
            {
                "id": position.id,
                "is_open": position.is_open,
                "is_active": position.is_active,
                "department_id": position.department_id,
                "role_code": position.role_code,
                "staff_type": position.staff_type,
            }
        )


class SpecialtyViewSet(viewsets.ModelViewSet):
    queryset = Specialty.objects.all().order_by("name")
    serializer_class = SpecialtySerializer
    filterset_fields = ("staff_type", "is_active")
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAdminDoctorOrReception()]
        return [IsAdmin()]

    def perform_create(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="CREATE_SPECIALTY",
            entity_type="Specialty",
            entity_id=instance.id,
            details={"name": instance.name, "staff_type": instance.staff_type},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_SPECIALTY",
            entity_type="Specialty",
            entity_id=instance.id,
            details={"name": instance.name, "staff_type": instance.staff_type},
            request=self.request,
        )

    def perform_destroy(self, instance):
        log_activity(
            user=self.request.user,
            action="DELETE_SPECIALTY",
            entity_type="Specialty",
            entity_id=instance.id,
            details={"name": instance.name},
            request=self.request,
        )
        instance.delete()
