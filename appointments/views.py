from django_filters import rest_framework as filters
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from django.utils import timezone

from appointments.models import Appointment, AppointmentRequest, AppointmentRequestStatus, AppointmentStatus
from appointments.serializers import AppointmentRequestSerializer, AppointmentSerializer
from audit.services import log_activity
from users.models import UserRole
from users.permissions import IsAdmin, IsAdminDoctorOrReception, IsAdminOrDoctor, IsAdminOrReception


class AppointmentFilter(filters.FilterSet):
    start_at__date__gte = filters.DateFilter(field_name="start_at", lookup_expr="date__gte")
    start_at__date__lte = filters.DateFilter(field_name="start_at", lookup_expr="date__lte")
    start_at__date = filters.DateFilter(field_name="start_at", lookup_expr="date")

    class Meta:
        model = Appointment
        fields = ["status", "doctor", "patient", "start_at__date__gte", "start_at__date__lte", "start_at__date"]


class AppointmentPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 500


class AppointmentViewSet(viewsets.ModelViewSet):
    queryset = Appointment.objects.select_related("patient", "doctor", "doctor__user").all().order_by("-start_at")
    serializer_class = AppointmentSerializer
    filterset_class = AppointmentFilter
    pagination_class = AppointmentPagination
    search_fields = ("patient__first_name", "patient__last_name", "doctor__user__username", "reason")
    ordering_fields = ("start_at", "end_at", "created_at")

    def get_permissions(self):
        if self.action in ("destroy",):
            return [IsAdmin()]
        if self.action in ("create", "update", "partial_update", "cancel", "confirm"):
            return [IsAdminOrReception()]
        if self.action in ("attend",):
            return [IsAdminOrDoctor()]
        return [IsAdminDoctorOrReception()]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_superuser or user.has_any_role(UserRole.ADMIN, UserRole.RECEPTION):
            return queryset
        if user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR) and hasattr(user, "staff_profile"):
            return queryset.filter(doctor=user.staff_profile)
        return queryset.none()

    def perform_create(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="CREATE_APPOINTMENT",
            entity_type="Appointment",
            entity_id=instance.id,
            details={"status": instance.status},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_APPOINTMENT",
            entity_type="Appointment",
            entity_id=instance.id,
            details={"status": instance.status},
            request=self.request,
        )

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        appointment = self.get_object()
        appointment.status = AppointmentStatus.CONFIRMED
        appointment.save()
        log_activity(
            user=request.user,
            action="CONFIRM_APPOINTMENT",
            entity_type="Appointment",
            entity_id=appointment.id,
            details={"status": appointment.status},
            request=request,
        )
        serializer = self.get_serializer(appointment)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        appointment = self.get_object()
        appointment.status = AppointmentStatus.CONFIRMED
        appointment.save()
        log_activity(
            user=request.user,
            action="VERIFY_APPOINTMENT",
            entity_type="Appointment",
            entity_id=appointment.id,
            details={"status": appointment.status},
            request=request,
        )
        serializer = self.get_serializer(appointment)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appointment = self.get_object()
        reason = request.data.get("reason", "").strip()
        if not reason:
            return Response({"detail": "Debes enviar 'reason' para cancelar la cita."}, status=status.HTTP_400_BAD_REQUEST)
        appointment.status = AppointmentStatus.CANCELLED
        appointment.cancellation_reason = reason
        appointment.cancelled_by = request.user
        appointment.save()
        log_activity(
            user=request.user,
            action="CANCEL_APPOINTMENT",
            entity_type="Appointment",
            entity_id=appointment.id,
            details={"reason": reason},
            request=request,
        )
        serializer = self.get_serializer(appointment)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def attend(self, request, pk=None):
        appointment = self.get_object()
        if request.user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR) and hasattr(
            request.user, "staff_profile"
        ):
            if appointment.doctor_id != request.user.staff_profile.id:
                return Response({"detail": "Solo puedes atender tus propias citas."}, status=status.HTTP_403_FORBIDDEN)
        appointment.status = AppointmentStatus.ATTENDED
        appointment.save()
        log_activity(
            user=request.user,
            action="ATTEND_APPOINTMENT",
            entity_type="Appointment",
            entity_id=appointment.id,
            details={"status": appointment.status},
            request=request,
        )
        serializer = self.get_serializer(appointment)
        return Response(serializer.data)

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"detail": "No se permite borrado fisico de citas. Usa cancelacion."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class AppointmentRequestViewSet(viewsets.ModelViewSet):
    """ViewSet for managing appointment requests from patients."""
    queryset = AppointmentRequest.objects.select_related(
        "patient", "preferred_doctor", "preferred_doctor__user", "reviewed_by"
    ).all().order_by("-created_at")
    serializer_class = AppointmentRequestSerializer
    pagination_class = AppointmentPagination

    def get_permissions(self):
        return [IsAdminOrReception()]

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Approve an appointment request and create the corresponding appointment."""
        from datetime import datetime, timedelta

        appointment_request = self.get_object()

        if appointment_request.status != AppointmentRequestStatus.PENDING:
            return Response(
                {"detail": "Solo se pueden aprobar solicitudes pendientes."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Verificar que hay un doctor asignado
        if not appointment_request.preferred_doctor:
            return Response(
                {"detail": "Debe asignar un doctor a la solicitud antes de aprobarla."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Crear datetime para la cita
        preferred_date = appointment_request.preferred_date
        preferred_time = appointment_request.preferred_time or datetime.strptime("09:00", "%H:%M").time()

        start_at = datetime.combine(preferred_date, preferred_time)

        # La cita dura 30 minutos por defecto
        end_at = start_at + timedelta(minutes=30)

        # Crear la cita
        appointment = Appointment.objects.create(
            patient=appointment_request.patient,
            doctor=appointment_request.preferred_doctor,
            appointment_type=appointment_request.appointment_type,
            start_at=start_at,
            end_at=end_at,
            reason=appointment_request.reason,
            status=AppointmentStatus.CONFIRMED,
        )

        # Update request status and link to the created appointment
        appointment_request.status = AppointmentRequestStatus.APPROVED
        appointment_request.reviewed_by = request.user
        appointment_request.reviewed_at = timezone.now()
        appointment_request.created_appointment = appointment
        appointment_request.save()

        log_activity(
            user=request.user,
            action="APPROVE_APPOINTMENT_REQUEST",
            entity_type="AppointmentRequest",
            entity_id=appointment_request.id,
            details={
                "patient_id": appointment_request.patient_id,
                "created_appointment_id": appointment.id,
            },
            request=request,
        )

        serializer = self.get_serializer(appointment_request)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Reject an appointment request with a reason."""
        appointment_request = self.get_object()

        if appointment_request.status != AppointmentRequestStatus.PENDING:
            return Response(
                {"detail": "Solo se pueden rechazar solicitudes pendientes."},
                status=status.HTTP_400_BAD_REQUEST
            )

        reason = request.data.get("reason", "").strip()
        if not reason:
            return Response(
                {"detail": "Debes indicar el motivo del rechazo."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Update request status
        appointment_request.status = AppointmentRequestStatus.REJECTED
        appointment_request.rejection_reason = reason
        appointment_request.reviewed_by = request.user
        appointment_request.reviewed_at = timezone.now()
        appointment_request.save()

        log_activity(
            user=request.user,
            action="REJECT_APPOINTMENT_REQUEST",
            entity_type="AppointmentRequest",
            entity_id=appointment_request.id,
            details={"patient_id": appointment_request.patient_id, "reason": reason},
            request=request,
        )

        serializer = self.get_serializer(appointment_request)
        return Response(serializer.data)
