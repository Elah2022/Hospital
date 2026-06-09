"""
Notificaciones push para la app movil (FASE 2 del ROADMAP).

- Registro del token del dispositivo (Expo Push Token).
- Servicio para enviar push a un dueno (personal o paciente).

Usa el servicio gratuito Expo Push (https://exp.host). El payload incluye
`sound` y `priority: high` para que llegue con la app cerrada; la vibracion
se dispara en la app al recibir el push (ver NotificationContext en la app).
"""
import logging

import requests
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from patients.models import MobileDeviceToken
from patients.mobile_auth import get_user_from_token

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


@api_view(['POST'])
@permission_classes([AllowAny])
def register_device(request):
    """
    Registra (o actualiza) el token push del dispositivo del usuario logueado.

    Body: { "expo_token": "ExponentPushToken[...]", "platform": "android|ios" }
    """
    kind, obj = get_user_from_token(request)
    if not kind:
        return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)

    expo_token = (request.data.get('expo_token') or '').strip()
    platform = (request.data.get('platform') or '').strip()
    if not expo_token:
        return Response({'error': 'expo_token requerido'}, status=status.HTTP_400_BAD_REQUEST)

    owner_id = obj.id
    # Un token pertenece a un solo dueno: upsert por expo_token
    device, _created = MobileDeviceToken.objects.update_or_create(
        expo_token=expo_token,
        defaults={
            'owner_kind': kind,
            'owner_id': owner_id,
            'platform': platform,
            'is_active': True,
        },
    )
    return Response({'success': True, 'id': device.id})


def _send_to_tokens(tokens, title, body, data=None, sound='default'):
    """Envia una push a una lista de Expo tokens. Devuelve cuantas se enviaron."""
    tokens = [t for t in tokens if t]
    if not tokens:
        return 0
    messages = [{
        'to': t,
        'title': title,
        'body': body,
        'data': data or {},
        'sound': sound,
        'priority': 'high',
        'channelId': 'default',
    } for t in tokens]
    try:
        resp = requests.post(
            EXPO_PUSH_URL,
            json=messages,
            headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
            timeout=10,
        )
        if resp.status_code != 200:
            logger.warning("Expo push fallo (%s): %s", resp.status_code, resp.text[:300])
            return 0
        return len(messages)
    except requests.RequestException as exc:
        logger.warning("Error enviando push: %s", exc)
        return 0


def send_push(owner_kind, owner_id, title, body, data=None, sound='default'):
    """Envia push a TODOS los dispositivos activos de un dueno."""
    tokens = list(
        MobileDeviceToken.objects
        .filter(owner_kind=owner_kind, owner_id=owner_id, is_active=True)
        .values_list('expo_token', flat=True)
    )
    return _send_to_tokens(tokens, title, body, data=data, sound=sound)


def send_push_to_user(user, title, body, data=None, sound='default'):
    """Push a un miembro del personal (users.User)."""
    if not user:
        return 0
    return send_push('staff', user.id, title, body, data=data, sound=sound)


def send_push_to_patient(patient, title, body, data=None, sound='default'):
    """Push a un paciente (patients.Patient)."""
    if not patient:
        return 0
    return send_push('patient', patient.id, title, body, data=data, sound=sound)


def notify_emergency(visit):
    """
    Avisa (push con vibracion) al personal asignado de un paciente cuando
    se crea una emergencia suya: medico tratante + enfermera(s) asignada(s).
    `visit` es un emergencies.EmergencyVisit.
    """
    patient = visit.patient
    name = f"{patient.first_name} {patient.last_name}".strip()
    title = "🚨 Emergencia"
    body = f"{name} requiere atencion inmediata."
    data = {'type': 'EMERGENCY', 'visit_id': visit.id, 'patient_id': patient.id}

    users = set()
    # Medico tratante de la emergencia (si tiene cuenta de usuario)
    doctor = getattr(visit, 'attending_doctor', None)
    if doctor and getattr(doctor, 'user_id', None):
        users.add(doctor.user)
    # Enfermeras asignadas al paciente (NursePatientAssignment.nurse = User)
    try:
        from patients.models import NursePatientAssignment
        for asg in NursePatientAssignment.objects.filter(patient=patient, is_active=True).select_related('nurse'):
            if asg.nurse_id:
                users.add(asg.nurse)
    except Exception:
        pass
    # Tambien el medico tratante de la habitacion (si esta hospitalizado)
    try:
        from rooms.models import RoomAllotment
        alot = RoomAllotment.objects.filter(patient=patient, status='ACTIVE').select_related('attending_doctor').first()
        if alot and alot.attending_doctor and getattr(alot.attending_doctor, 'user_id', None):
            users.add(alot.attending_doctor.user)
    except Exception:
        pass

    sent = 0
    for user in users:
        sent += send_push_to_user(user, title, body, data=data, sound='default')
    return sent
