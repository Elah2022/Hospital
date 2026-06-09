from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from audit.services import log_activity
from records.models import DataSource, IoTDevice, IoTDeviceStatus, MedicalRecord, MonitoringSession, PatientAllergy, VitalSigns
from records.serializers import (
    IoTDeviceSerializer,
    IoTReadingSerializer,
    MedicalRecordSerializer,
    PatientAllergySerializer,
    VitalSignsSerializer,
)
from users.models import UserRole
from users.permissions import IsAdmin, IsAdminOrDoctor, IsClinicalOrAdministrative


class MedicalRecordViewSet(viewsets.ModelViewSet):
    queryset = MedicalRecord.objects.select_related("patient", "doctor", "doctor__user", "appointment").all().order_by(
        "-created_at"
    )
    serializer_class = MedicalRecordSerializer
    filterset_fields = ("patient", "doctor")
    search_fields = ("diagnosis", "treatment", "clinical_notes", "patient__first_name", "patient__last_name")
    ordering_fields = ("created_at", "updated_at")

    def get_permissions(self):
        if self.action in ("list", "retrieve", "create", "update", "partial_update"):
            return [IsAdminOrDoctor()]
        return [IsAdmin()]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_superuser or user.has_role(UserRole.ADMIN):
            return queryset
        if user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR) and hasattr(user, "staff_profile"):
            return queryset.filter(doctor=user.staff_profile)
        return queryset.none()

    def perform_create(self, serializer):
        user = self.request.user
        if user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR):
            if not hasattr(user, "staff_profile"):
                raise ValidationError("El usuario medico no tiene perfil de personal medico.")
            instance = serializer.save(doctor=user.staff_profile, created_by=user)
        else:
            instance = serializer.save(created_by=user)
        log_activity(
            user=user,
            action="CREATE_MEDICAL_RECORD",
            entity_type="MedicalRecord",
            entity_id=instance.id,
            details={"patient_id": instance.patient_id},
            request=self.request,
        )

    def perform_update(self, serializer):
        user = self.request.user
        if user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR):
            if not hasattr(user, "staff_profile"):
                raise ValidationError("El usuario medico no tiene perfil de personal medico.")
            instance = serializer.save(doctor=user.staff_profile)
        else:
            instance = serializer.save()
        log_activity(
            user=user,
            action="UPDATE_MEDICAL_RECORD",
            entity_type="MedicalRecord",
            entity_id=instance.id,
            details={"patient_id": instance.patient_id},
            request=self.request,
        )

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"detail": "No se permite borrado fisico de historiales medicos."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class PatientAllergyViewSet(viewsets.ModelViewSet):
    queryset = PatientAllergy.objects.select_related("patient", "noted_by").all().order_by("-created_at")
    serializer_class = PatientAllergySerializer
    filterset_fields = ("patient", "severity", "is_active")
    search_fields = ("patient__first_name", "patient__last_name", "allergen", "reaction")
    ordering_fields = ("created_at", "severity")

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsClinicalOrAdministrative()]
        if self.action == "destroy":
            return [IsAdmin()]
        return [IsAdminOrDoctor()]

    def perform_create(self, serializer):
        instance = serializer.save(noted_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_PATIENT_ALLERGY",
            entity_type="PatientAllergy",
            entity_id=instance.id,
            details={"patient_id": instance.patient_id, "allergen": instance.allergen},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_PATIENT_ALLERGY",
            entity_type="PatientAllergy",
            entity_id=instance.id,
            details={"patient_id": instance.patient_id, "allergen": instance.allergen},
            request=self.request,
        )


class IoTDeviceViewSet(viewsets.ModelViewSet):
    """ViewSet para gestionar dispositivos IoT."""
    queryset = IoTDevice.objects.select_related("assigned_patient").all().order_by("-last_reading_at")
    serializer_class = IoTDeviceSerializer
    filterset_fields = ("device_type", "status", "assigned_patient", "is_active")
    search_fields = ("device_id", "name", "assigned_room")
    ordering_fields = ("last_reading_at", "created_at", "status")

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsClinicalOrAdministrative()]
        return [IsAdmin()]

    @action(detail=True, methods=["post"])
    def heartbeat(self, request, pk=None):
        """Actualiza el estado de conexion del dispositivo."""
        device = self.get_object()
        device.last_heartbeat = timezone.now()
        device.status = IoTDeviceStatus.ONLINE
        device.save(update_fields=["last_heartbeat", "status"])
        return Response({"status": "ok", "device_id": device.device_id})

    @action(detail=False, methods=["get"])
    def online(self, request):
        """Lista dispositivos actualmente en linea."""
        devices = self.queryset.filter(status=IoTDeviceStatus.ONLINE, is_active=True)
        serializer = self.get_serializer(devices, many=True)
        return Response(serializer.data)


class VitalSignsViewSet(viewsets.ModelViewSet):
    """ViewSet para gestionar signos vitales."""
    queryset = VitalSigns.objects.select_related("patient", "recorded_by", "iot_device").all()
    serializer_class = VitalSignsSerializer
    filterset_fields = ("patient", "status", "data_source")
    search_fields = ("patient__first_name", "patient__last_name", "room_number", "notes")
    ordering_fields = ("recorded_at", "status")

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsClinicalOrAdministrative()]
        if self.action == "destroy":
            return [IsAdmin()]
        return [IsClinicalOrAdministrative()]

    def get_queryset(self):
        queryset = super().get_queryset()
        patient_id = self.request.query_params.get("patient")
        if patient_id:
            queryset = queryset.filter(patient_id=patient_id)
        return queryset

    def perform_create(self, serializer):
        instance = serializer.save(recorded_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_VITAL_SIGNS",
            entity_type="VitalSigns",
            entity_id=instance.id,
            details={
                "patient_id": instance.patient_id,
                "status": instance.status,
                "source": instance.data_source,
            },
            request=self.request,
        )

    @action(detail=False, methods=["get"])
    def recent(self, request):
        """Lista los signos vitales mas recientes (ultimas 24 horas)."""
        since = timezone.now() - timezone.timedelta(hours=24)
        vitals = self.queryset.filter(recorded_at__gte=since).order_by("-recorded_at")[:50]
        serializer = self.get_serializer(vitals, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=["get"])
    def alerts(self, request):
        """Lista signos vitales con estado de alerta o critico."""
        vitals = self.queryset.filter(status__in=["WARNING", "CRITICAL"]).order_by("-recorded_at")[:20]
        serializer = self.get_serializer(vitals, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path="patient/(?P<patient_id>[^/.]+)/latest")
    def patient_latest(self, request, patient_id=None):
        """Obtiene el ultimo registro de signos vitales de un paciente."""
        vital = self.queryset.filter(patient_id=patient_id).first()
        if not vital:
            return Response({"detail": "No hay registros de signos vitales para este paciente."}, status=404)
        serializer = self.get_serializer(vital)
        return Response(serializer.data)


@api_view(["POST"])
@permission_classes([AllowAny])
def iot_reading(request):
    """
    Endpoint para recibir lecturas de sensores IoT (MAX30102, AD8232).
    Este endpoint es llamado directamente por los dispositivos IoT.
    """
    serializer = IoTReadingSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    device_id = data.get("device_id")

    # Buscar o crear el dispositivo
    try:
        device = IoTDevice.objects.get(device_id=device_id)
    except IoTDevice.DoesNotExist:
        return Response(
            {"error": f"Dispositivo {device_id} no registrado en el sistema."},
            status=status.HTTP_404_NOT_FOUND,
        )

    # Actualizar estado del dispositivo
    device.last_heartbeat = timezone.now()
    device.status = IoTDeviceStatus.ONLINE
    if data.get("battery_level"):
        device.battery_level = data["battery_level"]
    device.save(update_fields=["last_heartbeat", "status", "battery_level", "updated_at"])

    # Si hay paciente asignado, guardar los signos vitales
    patient = device.assigned_patient or (
        data.get("patient_id") and __import__("patients.models", fromlist=["Patient"]).Patient.objects.filter(
            id=data["patient_id"]
        ).first()
    )

    if patient:
        # Buscar sesion de monitoreo activa
        active_session = MonitoringSession.objects.filter(
            patient=patient, device=device, is_active=True
        ).first()

        vital_data = {
            "patient": patient,
            "iot_device": device,
            "monitoring_session": active_session,
            "data_source": DataSource.IOT_MAX30102 if device.device_type == "MAX30102" else DataSource.IOT_AD8232,
            "room_number": device.assigned_room,
        }

        # MAX30102 readings
        if data.get("heart_rate"):
            vital_data["heart_rate"] = data["heart_rate"]
            vital_data["heart_rate_source"] = DataSource.IOT_MAX30102
        if data.get("spo2"):
            vital_data["spo2"] = data["spo2"]
            vital_data["spo2_source"] = DataSource.IOT_MAX30102
        if data.get("signal_quality"):
            vital_data["signal_quality"] = data["signal_quality"]

        # AD8232 ECG readings
        if data.get("ecg_data"):
            vital_data["ecg_data"] = data["ecg_data"]
        if data.get("ecg_status"):
            vital_data["ecg_status"] = data["ecg_status"]

        # Crear registro de signos vitales
        vital = VitalSigns.objects.create(**vital_data)
        device.last_reading_at = timezone.now()
        device.save(update_fields=["last_reading_at"])

        return Response({
            "status": "ok",
            "vital_id": vital.id,
            "vital_status": vital.status,
            "message": "Lectura registrada exitosamente.",
        }, status=status.HTTP_201_CREATED)

    return Response({
        "status": "ok",
        "message": "Heartbeat registrado. No hay paciente asignado.",
    })


@api_view(["GET"])
@permission_classes([AllowAny])
def patient_realtime_vitals(request, patient_id):
    """
    Endpoint para obtener datos en tiempo real de un paciente.
    Devuelve: últimos signos vitales, datos ECG, estado de dispositivos conectados.
    """
    from patients.models import Patient

    try:
        patient = Patient.objects.get(pk=patient_id, is_active=True)
    except Patient.DoesNotExist:
        return Response({"error": "Paciente no encontrado"}, status=404)

    # Obtener dispositivos conectados a este paciente
    connected_devices = IoTDevice.objects.filter(assigned_patient=patient, is_active=True)

    # Obtener el último registro con datos ECG (últimos 30 segundos)
    recent_time = timezone.now() - timezone.timedelta(seconds=30)
    latest_ecg = VitalSigns.objects.filter(
        patient=patient,
        ecg_data__isnull=False,
        recorded_at__gte=recent_time
    ).order_by("-recorded_at").first()

    # Obtener el último registro de signos vitales
    latest_vital = VitalSigns.objects.filter(patient=patient).order_by("-recorded_at").first()

    # Construir respuesta
    response_data = {
        "patient_id": patient.id,
        "is_monitoring": connected_devices.exists(),
        "connected_devices": [
            {
                "id": d.id,
                "name": d.name,
                "type": d.device_type,
                "status": d.status,
            }
            for d in connected_devices
        ],
        "ecg_data": latest_ecg.ecg_data if latest_ecg else None,
        "ecg_timestamp": latest_ecg.recorded_at.isoformat() if latest_ecg else None,
        "vitals": None,
    }

    if latest_vital:
        # Verificar si los datos son recientes (últimos 10 segundos)
        data_age = (timezone.now() - latest_vital.recorded_at).total_seconds()
        is_data_fresh = data_age <= 10

        response_data["vitals"] = {
            "heart_rate": latest_vital.heart_rate,
            "spo2": latest_vital.spo2,
            "systolic_pressure": latest_vital.systolic_pressure,
            "diastolic_pressure": latest_vital.diastolic_pressure,
            "temperature": float(latest_vital.temperature) if latest_vital.temperature else None,
            "respiratory_rate": latest_vital.respiratory_rate,
            "status": latest_vital.status,
            "recorded_at": latest_vital.recorded_at.isoformat(),
            "ecg_status": latest_vital.ecg_status,
            "signal_quality": latest_vital.signal_quality,
            "is_data_fresh": is_data_fresh,
        }

    return Response(response_data)
