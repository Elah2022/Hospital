from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.response import Response

from audit.services import log_activity
from patients.models import Patient
from patients.serializers import PatientSerializer
from users.permissions import IsAdmin, IsAdminDoctorOrReception, IsAdminOrReception


class PatientViewSet(viewsets.ModelViewSet):
    queryset = Patient.objects.all().order_by("-created_at")
    serializer_class = PatientSerializer
    filterset_fields = ("medical_status", "is_active", "identity_document")
    search_fields = ("first_name", "last_name", "identity_document", "phone", "medical_record_number", "email")
    ordering_fields = ("created_at", "last_name", "medical_status")

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAdmin()]
        if self.action in ("create", "update", "partial_update"):
            return [IsAdminOrReception()]
        return [IsAdminDoctorOrReception()]

    def perform_create(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="CREATE_PATIENT",
            entity_type="Patient",
            entity_id=instance.id,
            details={"medical_record_number": instance.medical_record_number},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_PATIENT",
            entity_type="Patient",
            entity_id=instance.id,
            details={"medical_record_number": instance.medical_record_number},
            request=self.request,
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        force = request.query_params.get("force", "").lower() == "true"
        medical_record_number = instance.medical_record_number
        patient_id = instance.id

        if force:
            # Delete all related records first
            deleted_records = []
            # Delete in order of dependencies
            if hasattr(instance, "emergency_visits"):
                count = instance.emergency_visits.count()
                if count:
                    # Delete medical orders first
                    for visit in instance.emergency_visits.all():
                        if hasattr(visit, "medical_orders"):
                            visit.medical_orders.all().delete()
                    instance.emergency_visits.all().delete()
                    deleted_records.append(f"{count} emergency visits")
            if hasattr(instance, "appointments"):
                count = instance.appointments.count()
                if count:
                    instance.appointments.all().delete()
                    deleted_records.append(f"{count} appointments")
            if hasattr(instance, "episodes"):
                count = instance.episodes.count()
                if count:
                    instance.episodes.all().delete()
                    deleted_records.append(f"{count} episodes")
            if hasattr(instance, "invoices"):
                count = instance.invoices.count()
                if count:
                    instance.invoices.all().delete()
                    deleted_records.append(f"{count} invoices")
            if hasattr(instance, "medical_records"):
                count = instance.medical_records.count()
                if count:
                    instance.medical_records.all().delete()
                    deleted_records.append(f"{count} medical records")
            if hasattr(instance, "department_stays"):
                count = instance.department_stays.count()
                if count:
                    instance.department_stays.all().delete()
                    deleted_records.append(f"{count} department stays")
            if hasattr(instance, "lab_orders"):
                count = instance.lab_orders.count()
                if count:
                    instance.lab_orders.all().delete()
                    deleted_records.append(f"{count} lab orders")
            if hasattr(instance, "queue_tickets"):
                count = instance.queue_tickets.count()
                if count:
                    instance.queue_tickets.all().delete()
                    deleted_records.append(f"{count} queue tickets")
            if hasattr(instance, "room_allotments"):
                count = instance.room_allotments.count()
                if count:
                    instance.room_allotments.all().delete()
                    deleted_records.append(f"{count} room allotments")

        try:
            instance.delete()
            log_activity(
                user=request.user,
                action="DELETE_PATIENT",
                entity_type="Patient",
                entity_id=patient_id,
                details={"medical_record_number": medical_record_number, "force": force},
                request=request,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)
        except ProtectedError as e:
            # Get related model names
            related_objects = set()
            for obj in e.protected_objects:
                model_name = obj._meta.verbose_name
                related_objects.add(model_name)
            related_list = ", ".join(sorted(related_objects))
            return Response(
                {
                    "error": "Cannot delete patient",
                    "detail": f"This patient has related records: {related_list}.",
                    "related_records": list(related_objects),
                    "can_force": True,
                },
                status=status.HTTP_409_CONFLICT,
            )
