"""
Login unificado para la app movil (FASE 1 del ROADMAP).

Permite iniciar sesion a los 4 roles que tienen app:
  - Paciente (PATIENT)        -> entra con cedula (contrasena por defecto "123")
  - Enfermera (NURSE/HEAD_NURSE), Doctor (DOCTOR), Conserje (CONCIERGE)
                              -> entran con usuario (username) + contrasena real

Los demas roles (ADMIN, SUPERUSER, TECHNICIAN, RECEPTION) son rechazados:
usan la version web.
"""
from hashlib import sha256
import time

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from patients.models import Patient

User = get_user_model()

# Contrasena por defecto del paciente (igual que en mobile_api.py)
PATIENT_DEFAULT_PASSWORD = "123"

# Roles del personal que SI tienen app movil
STAFF_APP_ROLES = {"NURSE", "HEAD_NURSE", "DOCTOR", "CONCIERGE"}

# Como agrupa la app cada rol (bucket de navegacion)
ROLE_BUCKET = {
    "PATIENT": "patient",
    "NURSE": "nurse",
    "HEAD_NURSE": "nurse",
    "DOCTOR": "doctor",
    "CONCIERGE": "concierge",
}


def _make_token(prefix, obj_id):
    base = f"{prefix}_{obj_id}_{int(time.time())}"
    digest = sha256(base.encode()).hexdigest()[:20]
    return f"{prefix}_{obj_id}_{digest}"


def _staff_payload(user, request=None):
    """Datos basicos del personal para la app."""
    foto = None
    telefono = ''
    departamento = ''
    try:
        from staff.models import MedicalStaff
        ms = MedicalStaff.objects.select_related('job_position__department').filter(user=user).first()
        if ms:
            telefono = ms.phone or ''
            if ms.photo:
                url = ms.photo.url
                foto = request.build_absolute_uri(url) if request else url
            if ms.job_position and ms.job_position.department:
                departamento = ms.job_position.department.name
    except Exception:
        pass
    return {
        'id': user.id,
        'username': user.username,
        'role': user.role,
        'bucket': ROLE_BUCKET.get(user.role, 'unknown'),
        'nombre': user.first_name,
        'apellido': user.last_name,
        'email': user.email,
        'foto': foto,
        'telefono': telefono,
        'departamento': departamento,
    }


def _patient_payload(patient):
    return {
        'id': patient.id,
        'role': 'PATIENT',
        'bucket': 'patient',
        'cedula': patient.identity_document,
        'nombre': patient.first_name,
        'apellido': patient.last_name,
        'email': patient.email,
        'telefono': patient.phone,
        'foto': patient.photo.url if patient.photo else None,
    }


@api_view(['POST'])
@permission_classes([AllowAny])
def mobile_login(request):
    """
    Login unificado.

    Body acepta:
      - { "username": "...", "password": "..." }  (personal)
      - { "cedula": "...",   "password": "..." }  (paciente)
      - { "identifier": "...", "password": "..." } (cualquiera)
    """
    identifier = (
        request.data.get('username')
        or request.data.get('cedula')
        or request.data.get('identifier')
        or ''
    ).strip()
    password = (request.data.get('password') or '').strip()

    if not identifier or not password:
        return Response(
            {'error': 'Usuario/cedula y contrasena son requeridos'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 1) Intentar como PERSONAL (username + contrasena real de Django)
    user = User.objects.filter(username__iexact=identifier).first()
    if user is not None and user.check_password(password):
        if user.role not in STAFF_APP_ROLES:
            return Response(
                {'error': 'Tu rol no usa la app movil. Ingresa por la version web.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not user.is_active:
            return Response(
                {'error': 'Tu cuenta esta inactiva. Contacta al administrador.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response({
            'token': _make_token('staff', user.id),
            'role': user.role,
            'bucket': ROLE_BUCKET.get(user.role),
            'user': _staff_payload(user, request),
        })

    # 2) Intentar como PACIENTE (cedula + contrasena por defecto)
    patient = Patient.objects.filter(identity_document=identifier).first()
    if patient is not None:
        if password != PATIENT_DEFAULT_PASSWORD:
            return Response(
                {'error': 'Contrasena incorrecta'},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return Response({
            'token': _make_token('patient', patient.id),
            'role': 'PATIENT',
            'bucket': 'patient',
            'user': _patient_payload(patient),
        })

    return Response(
        {'error': 'Usuario o paciente no encontrado'},
        status=status.HTTP_404_NOT_FOUND,
    )


def get_user_from_token(request):
    """
    Resuelve el actor a partir del token.

    Devuelve una tupla (kind, obj):
      - ('staff', User)     si el token es de personal
      - ('patient', Patient) si es de paciente
      - (None, None)         si no es valido
    """
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Token '):
        return (None, None)
    token = auth_header.replace('Token ', '')
    parts = token.split('_')
    if len(parts) >= 2:
        prefix, raw_id = parts[0], parts[1]
        try:
            obj_id = int(raw_id)
        except ValueError:
            return (None, None)
        if prefix == 'staff':
            user = User.objects.filter(id=obj_id).first()
            if user and user.role in STAFF_APP_ROLES:
                return ('staff', user)
        elif prefix == 'patient':
            patient = Patient.objects.filter(id=obj_id).first()
            if patient:
                return ('patient', patient)
    return (None, None)


@api_view(['GET'])
@permission_classes([AllowAny])
def mobile_me(request):
    """Devuelve el perfil + rol del actor logueado (segun el token)."""
    kind, obj = get_user_from_token(request)
    if kind == 'staff':
        return Response(_staff_payload(obj, request))
    if kind == 'patient':
        return Response(_patient_payload(obj))
    return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)


@api_view(['GET'])
@permission_classes([AllowAny])
def staff_notifications(request):
    """Notificaciones del miembro del personal logueado."""
    kind, obj = get_user_from_token(request)
    if kind != 'staff':
        return Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    from ui.models import Notification
    qs = Notification.objects.filter(user=obj).order_by('-created_at')[:50]
    data = [{
        'id': n.id,
        'title': n.title,
        'message': n.message,
        'type': n.notification_type,
        'icon': n.icon,
        'is_read': n.is_read,
        'created_at': n.created_at.isoformat(),
    } for n in qs]
    unread = Notification.objects.filter(user=obj, is_read=False).count()
    return Response({'count': len(data), 'unread': unread, 'notifications': data})


@api_view(['POST'])
@permission_classes([AllowAny])
def staff_notifications_read_all(request):
    """Marca todas las notificaciones del personal como leidas."""
    kind, obj = get_user_from_token(request)
    if kind != 'staff':
        return Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    from ui.models import Notification
    Notification.objects.filter(user=obj, is_read=False).update(is_read=True)
    return Response({'success': True})


@api_view(['POST'])
@permission_classes([AllowAny])
def staff_notification_read(request, notif_id):
    """Marca UNA notificacion como leida."""
    kind, obj = get_user_from_token(request)
    if kind != 'staff':
        return Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    from ui.models import Notification
    Notification.objects.filter(id=notif_id, user=obj).update(is_read=True)
    return Response({'success': True})


@api_view(['POST', 'DELETE'])
@permission_classes([AllowAny])
def staff_notification_delete(request, notif_id):
    """Elimina UNA notificacion."""
    kind, obj = get_user_from_token(request)
    if kind != 'staff':
        return Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    from ui.models import Notification
    Notification.objects.filter(id=notif_id, user=obj).delete()
    return Response({'success': True})


@api_view(['POST', 'DELETE'])
@permission_classes([AllowAny])
def staff_notifications_clear(request):
    """Vacia TODAS las notificaciones del personal."""
    kind, obj = get_user_from_token(request)
    if kind != 'staff':
        return Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    from ui.models import Notification
    Notification.objects.filter(user=obj).delete()
    return Response({'success': True})
