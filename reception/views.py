from django.db import transaction
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from audit.services import log_activity
from patients.models import Patient
from reception.models import DeskAssignment, QueueStatus, QueueTicket, ServiceDesk, AdmissionType
from reception.serializers import DeskAssignmentSerializer, QueueTicketSerializer, ServiceDeskSerializer
from users.permissions import IsAdmin, IsAdminOrReception


class ServiceDeskViewSet(viewsets.ModelViewSet):
    queryset = ServiceDesk.objects.select_related("department").all().order_by("department__name", "code")
    serializer_class = ServiceDeskSerializer
    filterset_fields = ("department", "is_active")
    search_fields = ("code", "name", "department__name")
    ordering_fields = ("code", "created_at")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdmin()]
        return [IsAdminOrReception()]


class DeskAssignmentViewSet(viewsets.ModelViewSet):
    queryset = DeskAssignment.objects.select_related("desk", "staff", "staff__user").all()
    serializer_class = DeskAssignmentSerializer
    filterset_fields = ("desk", "staff", "is_active")
    search_fields = ("desk__code", "staff__user__username", "staff__first_name", "staff__last_name")
    ordering_fields = ("starts_at", "created_at")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminOrReception()]
        return [IsAdminOrReception()]

    @action(detail=False, methods=["post"], url_path="assign-self")
    def assign_self(self, request):
        staff = getattr(request.user, "staff_profile", None)
        if not staff:
            return Response({"detail": "No tienes perfil de empleado activo."}, status=status.HTTP_400_BAD_REQUEST)

        desk_id = request.data.get("desk_id")
        if not desk_id:
            return Response({"detail": "desk_id es obligatorio."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            now = timezone.now()
            active_for_staff = DeskAssignment.objects.filter(staff=staff, is_active=True).first()
            active_for_desk = DeskAssignment.objects.filter(desk_id=desk_id, is_active=True).first()

            if active_for_desk and active_for_desk.staff_id != staff.id:
                occupant = active_for_desk.staff
                name = f"{occupant.first_name} {occupant.last_name}".strip() if occupant else ""
                detail = f"Caja ocupada por {name or 'otro usuario'}."
                return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

            if active_for_staff and str(active_for_staff.desk_id) == str(desk_id):
                return Response({"detail": "Ya tienes esta caja asignada."}, status=status.HTTP_400_BAD_REQUEST)

            if active_for_staff and active_for_staff.is_active:
                active_for_staff.is_active = False
                active_for_staff.ends_at = now
                active_for_staff.save(update_fields=["is_active", "ends_at"])

            assignment = DeskAssignment.objects.create(desk_id=desk_id, staff=staff, starts_at=now, is_active=True)

        log_activity(
            user=request.user,
            action="ASSIGN_SERVICE_DESK",
            entity_type="DeskAssignment",
            entity_id=assignment.id,
            details={"desk_id": assignment.desk_id, "staff_id": staff.id},
            request=request,
        )
        return Response(self.get_serializer(assignment).data, status=status.HTTP_201_CREATED)


class QueueTicketViewSet(viewsets.ModelViewSet):
    queryset = QueueTicket.objects.select_related("patient", "department", "desk").all()
    serializer_class = QueueTicketSerializer
    filterset_fields = ("department", "status", "ticket_date", "admission_type", "desk")
    search_fields = ("patient__first_name", "patient__last_name", "patient__identity_document")
    ordering_fields = ("created_at", "sequence_number", "called_at")

    def get_permissions(self):
        if self.action in ("kiosk", "display"):
            return [AllowAny()]
        if self.action in (
            "create",
            "update",
            "partial_update",
            "call_next",
            "assign_patient",
            "start_service",
            "complete",
            "cancel",
        ):
            return [IsAdminOrReception()]
        return [IsAdminOrReception()]

    def _get_active_assignment(self, request):
        staff = getattr(request.user, "staff_profile", None)
        if not staff:
            return None
        return DeskAssignment.objects.filter(staff=staff, is_active=True).select_related("desk").first()

    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_QUEUE_TICKET",
            entity_type="QueueTicket",
            entity_id=instance.id,
            details={"department_id": instance.department_id, "ticket": instance.ticket_label},
            request=self.request,
        )

    @action(detail=False, methods=["post"], url_path="call-next")
    def call_next(self, request):
        department_id = request.data.get("department_id")
        admission_type = request.data.get("admission_type")
        desk_id = request.data.get("desk_id")
        if not department_id:
            return Response({"detail": "department_id es obligatorio."}, status=status.HTTP_400_BAD_REQUEST)

        if not request.user.is_superuser and getattr(request.user, "role", None) != "ADMIN":
            active_assignment = self._get_active_assignment(request)
            if not active_assignment:
                return Response(
                    {"detail": "No tienes caja asignada. Selecciona una caja primero."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if desk_id and str(active_assignment.desk_id) != str(desk_id):
                return Response(
                    {"detail": f"Tu caja activa es {active_assignment.desk.code}. Cambia la asignacion si necesitas otra."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            desk_id = active_assignment.desk_id

        queryset = QueueTicket.objects.filter(
            department_id=department_id,
            status=QueueStatus.WAITING,
        )
        if admission_type:
            queryset = queryset.filter(admission_type=admission_type)
        ticket = queryset.order_by("sequence_number").first()
        if not ticket:
            return Response({"detail": "No hay turnos en espera."}, status=status.HTTP_404_NOT_FOUND)
        ticket.status = QueueStatus.CALLED
        ticket.called_at = timezone.now()
        ticket.called_by = request.user
        if desk_id:
            ticket.desk_id = desk_id
        ticket.save()
        log_activity(
            user=request.user,
            action="CALL_QUEUE_TICKET",
            entity_type="QueueTicket",
            entity_id=ticket.id,
            details={"ticket": ticket.ticket_label, "desk_id": ticket.desk_id},
            request=request,
        )
        return Response(self.get_serializer(ticket).data)

    @action(detail=False, methods=["post"], url_path="kiosk")
    def kiosk(self, request):
        identity_document = (request.data.get("identity_document") or "").strip()
        if not identity_document:
            return Response({"detail": "identity_document es obligatorio."}, status=status.HTTP_400_BAD_REQUEST)

        payload = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        payload["document_input"] = identity_document
        payload.pop("identity_document", None)
        payload.pop("notes", None)
        serializer = self.get_serializer(data=payload)
        serializer.is_valid(raise_exception=True)
        patient = Patient.objects.filter(identity_document__iexact=identity_document).first()
        ticket = serializer.save(
            status=QueueStatus.WAITING,
            patient=patient,
            desk=None,
            created_by=None,
            called_by=None,
        )
        return Response(self.get_serializer(ticket).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="assign-patient")
    def assign_patient(self, request, pk=None):
        ticket = self.get_object()
        if ticket.status not in (QueueStatus.CALLED, QueueStatus.IN_SERVICE):
            return Response(
                {"detail": "Solo puedes asignar paciente a un turno llamado."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        patient_id = request.data.get("patient_id") or request.data.get("patient")
        if not patient_id:
            return Response({"detail": "patient_id es obligatorio."}, status=status.HTTP_400_BAD_REQUEST)

        if not request.user.is_superuser and getattr(request.user, "role", None) != "ADMIN":
            active_assignment = self._get_active_assignment(request)
            if not active_assignment:
                return Response(
                    {"detail": "No tienes caja asignada. Selecciona una caja primero."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if ticket.desk_id and str(ticket.desk_id) != str(active_assignment.desk_id):
                return Response(
                    {"detail": "Este turno no pertenece a tu caja."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        if ticket.patient_id and not (request.user.is_superuser or getattr(request.user, "role", None) == "ADMIN"):
            return Response({"detail": "Este turno ya tiene paciente asignado."}, status=status.HTTP_400_BAD_REQUEST)

        ticket.patient_id = patient_id
        notes = request.data.get("notes")
        if notes:
            ticket.notes = notes
        if ticket.status == QueueStatus.CALLED:
            ticket.status = QueueStatus.IN_SERVICE
            ticket.started_at = timezone.now()
        ticket.save()
        try:
            from episodes.models import CareEpisode, EpisodeStatus, EpisodeType

            episode_type_map = {
                AdmissionType.EMERGENCY: EpisodeType.EMERGENCY,
                AdmissionType.HOSPITALIZATION: EpisodeType.HOSPITALIZATION,
                AdmissionType.OUTPATIENT: EpisodeType.OUTPATIENT,
            }
            if not CareEpisode.objects.filter(source_ticket=ticket).exists():
                episode = CareEpisode.objects.create(
                    patient=ticket.patient,
                    department=ticket.department,
                    episode_type=episode_type_map.get(ticket.admission_type, EpisodeType.OUTPATIENT),
                    status=EpisodeStatus.WAITING,
                    source_ticket=ticket,
                    created_by=request.user,
                    reason="Ingreso desde recepcion",
                )
                log_activity(
                    user=request.user,
                    action="NOTIFY_DOCTOR_ARRIVAL",
                    entity_type="CareEpisode",
                    entity_id=episode.id,
                    details={"ticket": ticket.ticket_label, "department_id": ticket.department_id},
                    request=request,
                )
        except Exception:
            pass
        log_activity(
            user=request.user,
            action="ASSIGN_QUEUE_TICKET_PATIENT",
            entity_type="QueueTicket",
            entity_id=ticket.id,
            details={"ticket": ticket.ticket_label, "patient_id": ticket.patient_id},
            request=request,
        )
        return Response(self.get_serializer(ticket).data)

    @action(detail=True, methods=["post"], url_path="start")
    def start_service(self, request, pk=None):
        ticket = self.get_object()
        if ticket.status != QueueStatus.CALLED:
            return Response({"detail": "El turno no esta en estado LLAMADO."}, status=status.HTTP_400_BAD_REQUEST)
        ticket.status = QueueStatus.IN_SERVICE
        ticket.started_at = timezone.now()
        ticket.save()
        return Response(self.get_serializer(ticket).data)

    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        ticket = self.get_object()
        ticket.status = QueueStatus.COMPLETED
        ticket.closed_at = timezone.now()
        ticket.save()
        return Response(self.get_serializer(ticket).data)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        ticket = self.get_object()
        ticket.status = QueueStatus.CANCELLED
        ticket.closed_at = timezone.now()
        ticket.save()
        return Response(self.get_serializer(ticket).data)

    @action(detail=False, methods=["get"], url_path="display")
    def display(self, request):
        department_id = request.query_params.get("department")
        if not department_id:
            return Response({"detail": "department es obligatorio."}, status=status.HTTP_400_BAD_REQUEST)
        tickets = (
            QueueTicket.objects.filter(
                department_id=department_id,
                status__in=[QueueStatus.CALLED, QueueStatus.IN_SERVICE],
            )
            .select_related("desk")
            .order_by("-called_at")[:6]
        )
        data = []
        for ticket in tickets:
            data.append(
                {
                    "ticket_label": ticket.ticket_label,
                    "desk_code": ticket.desk.code if ticket.desk_id else "",
                    "desk_name": ticket.desk.name if ticket.desk_id else "",
                    "status": ticket.status,
                    "called_at": ticket.called_at,
                }
            )
        return Response(data)
