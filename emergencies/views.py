from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import F
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response


class ModelValidationMixin:
    """Translate model validation / integrity / unexpected errors into clean
    JSON responses instead of bubbling up as HTML 500 pages, so the frontend
    can always parse the response."""

    def handle_exception(self, exc):
        if isinstance(exc, DjangoValidationError):
            detail = getattr(exc, "message_dict", None) or getattr(exc, "messages", None) or [str(exc)]
            return Response(detail, status=status.HTTP_400_BAD_REQUEST)
        if isinstance(exc, IntegrityError):
            return Response(
                {"detail": "No se pudo completar la operacion: el registro ya existe o viola una restriccion."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Let DRF handle its own exceptions (auth, validation, permissions...)
        from rest_framework.exceptions import APIException
        from django.http import Http404
        from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
        if isinstance(exc, (APIException, Http404, DjangoPermissionDenied)):
            return super().handle_exception(exc)
        # Last resort: never return HTML. Return a JSON 400 with the message.
        return Response(
            {"detail": f"Error al procesar la solicitud: {exc}"},
            status=status.HTTP_400_BAD_REQUEST,
        )

from audit.services import log_activity
from departments.models import Department, DepartmentCareModel, DepartmentUnit
from emergencies.models import (
    EmergencyConsultation,
    EmergencyTriage,
    EmergencyVisit,
    EmergencyVisitStatus,
    MedicalOrder,
    MedicalOrderStatus,
    MedicalOrderType,
    PharmacyDispense,
)
from emergencies.serializers import (
    EmergencyConsultationSerializer,
    EmergencyTriageSerializer,
    EmergencyVisitSerializer,
    MedicalOrderSerializer,
    PharmacyDispenseSerializer,
)
from emergencies.services import build_patient_clinical_history, sync_expired_order_status
from records.models import MedicalRecord
from users.models import UserRole
from users.permissions import (
    DepartmentPermissionRequired,
    IsAdmin,
    IsClinicalOrAdministrative,
    IsEmergencyDoctor,
    IsNurseOrReception,
    IsPharmacistOrAdministrative,
)


class EmergencyVisitViewSet(ModelValidationMixin, viewsets.ModelViewSet):
    queryset = EmergencyVisit.objects.select_related(
        "patient",
        "department",
        "unit",
        "registered_by",
        "attending_doctor",
        "attending_doctor__user",
        "referral_department",
    ).all()
    serializer_class = EmergencyVisitSerializer
    filterset_fields = ("department", "unit", "status", "patient")
    search_fields = ("patient__first_name", "patient__last_name", "patient__identity_document", "reason_for_visit")
    ordering_fields = ("arrival_at", "created_at", "updated_at")

    def get_permissions(self):
        if self.action == "create":
            return [IsNurseOrReception()]
        if self.action in ("update", "partial_update"):
            return [IsNurseOrReception()]
        if self.action == "set_waiting":
            return [IsClinicalOrAdministrative()]
        if self.action in ("call_patient", "start_consultation", "pending_pharmacy", "discharge", "refer"):
            return [IsEmergencyDoctor()]
        if self.action == "destroy":
            return [IsAdmin()]
        if self.action == "queue":
            return [IsClinicalOrAdministrative()]
        return [IsClinicalOrAdministrative()]

    def get_department_id(self, request):
        if getattr(self, "action", None) in ("list", "queue"):
            return request.query_params.get("department") or request.query_params.get("department_id")
        if getattr(self, "action", None) in ("create",):
            return request.data.get("department")
        if getattr(self, "action", None) in ("update", "partial_update", "set_waiting", "start_consultation", "pending_pharmacy", "discharge", "refer", "history"):
            obj = self.get_object()
            return obj.department_id
        return None

    def perform_create(self, serializer):
        unit = serializer.validated_data.get("unit")
        department = serializer.validated_data.get("department")
        if not unit and department and department.code == "emergencias":
            unit = DepartmentUnit.objects.filter(
                department=department, unit_type="CLINIC", is_active=True
            ).first()
        instance = serializer.save(
            registered_by=self.request.user,
            status=EmergencyVisitStatus.REGISTERED,
            unit=unit,
        )
        log_activity(
            user=self.request.user,
            action="REGISTER_EMERGENCY_VISIT",
            entity_type="EmergencyVisit",
            entity_id=instance.id,
            details={"patient_id": instance.patient_id, "department": instance.department.code},
            request=self.request,
        )

    @action(detail=False, methods=["get"])
    def queue(self, request):
        queryset = self.get_queryset().filter(
            status__in=[
                EmergencyVisitStatus.REGISTERED,
                EmergencyVisitStatus.WAITING,
                EmergencyVisitStatus.CALLED,
                EmergencyVisitStatus.IN_CONSULTATION,
                EmergencyVisitStatus.PENDING_PHARMACY,
            ]
        )
        department_id = request.query_params.get("department_id")
        if department_id:
            queryset = queryset.filter(department_id=department_id)
        queryset = queryset.order_by(F("triage__triage_level").asc(nulls_last=True), "arrival_at")
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def set_waiting(self, request, pk=None):
        visit = self.get_object()
        visit.status = EmergencyVisitStatus.WAITING
        visit.attending_doctor = None
        visit.save()
        log_activity(
            user=request.user,
            action="EMERGENCY_VISIT_WAITING",
            entity_type="EmergencyVisit",
            entity_id=visit.id,
            details={"status": visit.status},
            request=request,
        )
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def call_patient(self, request, pk=None):
        visit = self.get_object()
        if not hasattr(request.user, "staff_profile"):
            raise ValidationError("El usuario no tiene perfil medico asignado.")
        visit.status = EmergencyVisitStatus.CALLED
        visit.attending_doctor = request.user.staff_profile
        visit.save()
        log_activity(
            user=request.user,
            action="EMERGENCY_VISIT_CALL_PATIENT",
            entity_type="EmergencyVisit",
            entity_id=visit.id,
            details={"doctor_id": visit.attending_doctor_id},
            request=request,
        )
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def start_consultation(self, request, pk=None):
        visit = self.get_object()
        if not hasattr(request.user, "staff_profile"):
            raise ValidationError("El usuario no tiene perfil medico asignado.")
        visit.status = EmergencyVisitStatus.IN_CONSULTATION
        visit.attending_doctor = request.user.staff_profile
        visit.save()
        log_activity(
            user=request.user,
            action="EMERGENCY_VISIT_START_CONSULTATION",
            entity_type="EmergencyVisit",
            entity_id=visit.id,
            details={"doctor_id": visit.attending_doctor_id},
            request=request,
        )
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def pending_pharmacy(self, request, pk=None):
        visit = self.get_object()
        visit.status = EmergencyVisitStatus.PENDING_PHARMACY
        visit.save()
        log_activity(
            user=request.user,
            action="EMERGENCY_VISIT_PENDING_PHARMACY",
            entity_type="EmergencyVisit",
            entity_id=visit.id,
            details={"status": visit.status},
            request=request,
        )
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def discharge(self, request, pk=None):
        visit = self.get_object()
        visit.status = EmergencyVisitStatus.DISCHARGED
        visit.discharge_notes = request.data.get("discharge_notes", visit.discharge_notes)
        visit.closed_at = timezone.now()
        visit.save()
        log_activity(
            user=request.user,
            action="EMERGENCY_VISIT_DISCHARGE",
            entity_type="EmergencyVisit",
            entity_id=visit.id,
            details={"status": visit.status},
            request=request,
        )
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def refer(self, request, pk=None):
        visit = self.get_object()
        referral_department_id = request.data.get("referral_department_id")
        if not referral_department_id:
            return Response(
                {"detail": "Debes enviar referral_department_id para remitir al paciente."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        visit.referral_department_id = referral_department_id
        visit.status = EmergencyVisitStatus.REFERRED
        visit.closed_at = timezone.now()
        visit.save()
        log_activity(
            user=request.user,
            action="EMERGENCY_VISIT_REFER",
            entity_type="EmergencyVisit",
            entity_id=visit.id,
            details={"referral_department_id": referral_department_id},
            request=request,
        )
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        visit = self.get_object()
        return Response(build_patient_clinical_history(visit.patient))

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"detail": "No se permite eliminar visitas de emergencias. Usa estados de cierre."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class EmergencyTriageViewSet(ModelValidationMixin, viewsets.ModelViewSet):
    queryset = EmergencyTriage.objects.select_related("visit", "recorded_by").all()
    serializer_class = EmergencyTriageSerializer
    filterset_fields = ("visit", "triage_level")
    ordering_fields = ("created_at", "triage_level")

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAdmin()]
        return [IsNurseOrReception()]

    def get_department_id(self, request):
        if getattr(self, "action", None) in ("create",):
            visit_id = request.data.get("visit")
        else:
            visit_id = request.query_params.get("visit")
        if visit_id:
            try:
                return EmergencyVisit.objects.values_list("department_id", flat=True).get(pk=visit_id)
            except EmergencyVisit.DoesNotExist:
                return None
        return None

    def perform_create(self, serializer):
        # Extract extra fields before saving (they're not part of the model)
        unit_id = self.request.data.get("unit_id")
        attending_doctor_id = self.request.data.get("attending_doctor_id")

        triage = serializer.save(recorded_by=self.request.user)
        if triage.visit.status == EmergencyVisitStatus.REGISTERED:
            triage.visit.status = EmergencyVisitStatus.WAITING
            triage.visit.save(update_fields=["status", "updated_at"])

        # Manual unit assignment if provided
        if unit_id:
            try:
                manual_unit = DepartmentUnit.objects.get(pk=unit_id, is_active=True)
                triage.visit.unit = manual_unit
                triage.visit.save(update_fields=["unit", "updated_at"])
            except DepartmentUnit.DoesNotExist:
                pass
        # Automatic unit assignment based on triage level (only if no manual unit)
        elif triage.visit.department.code == "emergencias":
            target_unit = None

            if triage.triage_level in (1, 2):
                # Level 1-2 (Red/Orange): Resuscitation/Trauma room - HOSPITALIZATION unit
                target_unit = DepartmentUnit.objects.filter(
                    department=triage.visit.department,
                    unit_type="HOSPITALIZATION",
                    is_active=True,
                ).first()
            elif triage.triage_level == 3:
                # Level 3 (Yellow): Emergency box - CLINIC unit (prefer "box" or "urgencias" in name)
                target_unit = DepartmentUnit.objects.filter(
                    department=triage.visit.department,
                    unit_type="CLINIC",
                    is_active=True,
                    name__icontains="box",
                ).first()
                if not target_unit:
                    target_unit = DepartmentUnit.objects.filter(
                        department=triage.visit.department,
                        unit_type="CLINIC",
                        is_active=True,
                    ).exclude(name__icontains="menor").exclude(name__icontains="consultorio").first()
            else:
                # Level 4-5 (Green/Blue): Minor emergency clinic - CLINIC unit (prefer "menor" or "consultorio")
                target_unit = DepartmentUnit.objects.filter(
                    department=triage.visit.department,
                    unit_type="CLINIC",
                    is_active=True,
                    name__icontains="menor",
                ).first()
                if not target_unit:
                    target_unit = DepartmentUnit.objects.filter(
                        department=triage.visit.department,
                        unit_type="CLINIC",
                        is_active=True,
                        name__icontains="consultorio",
                    ).first()
                if not target_unit:
                    # Fallback to any CLINIC unit
                    target_unit = DepartmentUnit.objects.filter(
                        department=triage.visit.department,
                        unit_type="CLINIC",
                        is_active=True,
                    ).last()

            if target_unit and triage.visit.unit_id != target_unit.id:
                triage.visit.unit = target_unit
                triage.visit.save(update_fields=["unit", "updated_at"])

        # Assign attending doctor if provided
        if attending_doctor_id:
            from staff.models import MedicalStaff
            try:
                doctor = MedicalStaff.objects.get(pk=attending_doctor_id, is_active=True)
                triage.visit.attending_doctor = doctor
                triage.visit.save(update_fields=["attending_doctor", "updated_at"])
            except MedicalStaff.DoesNotExist:
                pass

        log_activity(
            user=self.request.user,
            action="CREATE_EMERGENCY_TRIAGE",
            entity_type="EmergencyTriage",
            entity_id=triage.id,
            details={
                "visit_id": triage.visit_id,
                "triage_level": triage.triage_level,
                "unit_id": triage.visit.unit_id,
                "attending_doctor_id": triage.visit.attending_doctor_id,
            },
            request=self.request,
        )


class EmergencyConsultationViewSet(viewsets.ModelViewSet):
    queryset = EmergencyConsultation.objects.select_related("visit", "doctor", "doctor__user").all()
    serializer_class = EmergencyConsultationSerializer
    filterset_fields = ("visit", "doctor")
    ordering_fields = ("created_at",)

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAdmin()]
        return [IsEmergencyDoctor()]

    def get_department_id(self, request):
        if getattr(self, "action", None) in ("create",):
            visit_id = request.data.get("visit")
        else:
            visit_id = request.query_params.get("visit")
        if visit_id:
            try:
                return EmergencyVisit.objects.values_list("department_id", flat=True).get(pk=visit_id)
            except EmergencyVisit.DoesNotExist:
                return None
        return None

    def perform_create(self, serializer):
        if not hasattr(self.request.user, "staff_profile"):
            raise ValidationError("El usuario no tiene perfil medico asignado.")
        if self.request.user.staff_profile.job_position and self.request.user.staff_profile.job_position.unit_id:
            visit_unit_id = serializer.validated_data["visit"].unit_id
            if visit_unit_id and visit_unit_id != self.request.user.staff_profile.job_position.unit_id:
                raise ValidationError("El medico no pertenece a la unidad asignada a la visita.")
        consultation = serializer.save(doctor=self.request.user.staff_profile)
        consultation.visit.status = EmergencyVisitStatus.IN_CONSULTATION
        consultation.visit.attending_doctor = self.request.user.staff_profile
        consultation.visit.save(update_fields=["status", "attending_doctor", "updated_at"])

        MedicalRecord.objects.create(
            patient=consultation.visit.patient,
            doctor=self.request.user.staff_profile,
            diagnosis=consultation.preliminary_diagnosis,
            treatment=consultation.medical_conduct,
            clinical_notes=consultation.notes,
            created_by=self.request.user,
        )

        log_activity(
            user=self.request.user,
            action="CREATE_EMERGENCY_CONSULTATION",
            entity_type="EmergencyConsultation",
            entity_id=consultation.id,
            details={"visit_id": consultation.visit_id, "doctor_id": consultation.doctor_id},
            request=self.request,
        )


class MedicalOrderViewSet(viewsets.ModelViewSet):
    queryset = MedicalOrder.objects.select_related("visit", "patient", "prescribed_by", "prescribed_by__user").prefetch_related(
        "medications"
    )
    serializer_class = MedicalOrderSerializer
    filterset_fields = ("visit", "patient", "order_type", "status", "prescribed_by")
    search_fields = ("code", "patient__first_name", "patient__last_name", "instructions")
    ordering_fields = ("created_at", "expires_at")

    def get_permissions(self):
        if self.action in ("validate_code",):
            self.required_department_permission = "PHARMACY_VALIDATE_ORDER"
            return [IsPharmacistOrAdministrative(), DepartmentPermissionRequired()]
        if self.action in ("create", "update", "partial_update", "destroy"):
            self.required_department_permission = "EMERGENCY_MED_ORDER_CREATE"
            return [IsEmergencyDoctor(), DepartmentPermissionRequired()]
        return [IsClinicalOrAdministrative()]

    def get_department_id(self, request):
        if getattr(self, "action", None) in ("validate_code",):
            return request.data.get("pharmacy_department_id")
        if getattr(self, "action", None) in ("create",):
            visit_id = request.data.get("visit")
        else:
            visit_id = request.query_params.get("visit")
        if visit_id:
            try:
                return EmergencyVisit.objects.values_list("department_id", flat=True).get(pk=visit_id)
            except EmergencyVisit.DoesNotExist:
                return None
        return None

    def perform_create(self, serializer):
        if not hasattr(self.request.user, "staff_profile"):
            raise ValidationError("El usuario no tiene perfil medico asignado.")
        visit = serializer.validated_data["visit"]
        order = serializer.save(
            prescribed_by=self.request.user.staff_profile,
            patient=visit.patient,
            status=MedicalOrderStatus.PENDING,
        )
        log_activity(
            user=self.request.user,
            action="CREATE_MEDICAL_ORDER",
            entity_type="MedicalOrder",
            entity_id=order.id,
            details={"code": order.code, "order_type": order.order_type},
            request=self.request,
        )

    @action(detail=False, methods=["post"], url_path="validate-code")
    def validate_code(self, request):
        code = request.data.get("code", "").strip().upper()
        department_id = request.data.get("pharmacy_department_id")
        notes = request.data.get("notes", "").strip()
        if not code:
            return Response({"detail": "Debes enviar el codigo de orden."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            order = MedicalOrder.objects.select_related("visit").get(code=code)
        except MedicalOrder.DoesNotExist:
            return Response({"detail": "Codigo invalido."}, status=status.HTTP_404_NOT_FOUND)

        sync_expired_order_status(order)
        order.refresh_from_db()

        if order.order_type != MedicalOrderType.MEDICATION:
            return Response({"detail": "Solo ordenes de medicamentos se validan en farmacia."}, status=status.HTTP_400_BAD_REQUEST)
        if order.status == MedicalOrderStatus.DELIVERED:
            return Response({"detail": "Esta orden ya fue entregada y no puede reutilizarse."}, status=status.HTTP_409_CONFLICT)
        if order.status == MedicalOrderStatus.EXPIRED or order.is_expired():
            if order.status != MedicalOrderStatus.EXPIRED:
                order.status = MedicalOrderStatus.EXPIRED
                order.save(update_fields=["status", "updated_at"])
            return Response({"detail": "La orden esta vencida."}, status=status.HTTP_400_BAD_REQUEST)
        if order.status != MedicalOrderStatus.PENDING:
            return Response({"detail": f"La orden no esta disponible para entrega (estado {order.status})."}, status=400)

        pharmacy_department = None
        if department_id:
            pharmacy_department = Department.objects.filter(id=department_id, is_active=True).first()
        if not pharmacy_department:
            pharmacy_department = Department.objects.filter(
                is_active=True, care_model=DepartmentCareModel.ADMINISTRATIVE
            ).order_by("id").first()
        if not pharmacy_department:
            return Response(
                {"detail": "No existe un departamento administrativo activo para farmacia."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order.status = MedicalOrderStatus.DELIVERED
        order.delivered_by = request.user
        order.delivered_at = timezone.now()
        order.save()

        PharmacyDispense.objects.create(
            medical_order=order,
            validated_by=request.user,
            pharmacy_department=pharmacy_department,
            notes=notes,
        )

        log_activity(
            user=request.user,
            action="DISPENSE_MEDICAL_ORDER",
            entity_type="MedicalOrder",
            entity_id=order.id,
            details={"code": order.code, "pharmacy_department_id": pharmacy_department.id},
            request=request,
        )
        return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)


class PharmacyDispenseViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PharmacyDispense.objects.select_related("medical_order", "validated_by", "pharmacy_department").all()
    serializer_class = PharmacyDispenseSerializer
    filterset_fields = ("pharmacy_department", "validated_by")
    search_fields = ("medical_order__code", "validated_by__username")
    ordering_fields = ("dispensed_at",)
    permission_classes = (IsPharmacistOrAdministrative, DepartmentPermissionRequired)
    required_department_permission = "PHARMACY_VALIDATE_ORDER"

    def get_department_id(self, request):
        return request.query_params.get("pharmacy_department") or request.query_params.get("pharmacy_department_id")
