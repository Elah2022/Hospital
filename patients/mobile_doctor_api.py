"""
API movil del Doctor (FASE 5 del ROADMAP).

Reusa la logica de la web:
  - pacientes hospitalizados del doctor (medico tratante o de piso)
  - pacientes de las citas de hoy
  - agenda del dia
  - detalle del paciente con tendencia de signos vitales
"""
from datetime import date

from django.db.models import Q
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from patients.mobile_auth import get_user_from_token


def _require_doctor(request):
    """Devuelve (user, medicalstaff, error). Si no es doctor valido -> error."""
    kind, obj = get_user_from_token(request)
    if kind != 'staff' or obj.role != 'DOCTOR':
        return None, None, Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    from staff.models import MedicalStaff
    staff = MedicalStaff.objects.filter(user=obj).first()
    if not staff:
        return None, None, Response({'error': 'Perfil de doctor no encontrado'}, status=status.HTTP_404_NOT_FOUND)
    return obj, staff, None


def _room_of(patient):
    from rooms.models import RoomAllotment
    a = RoomAllotment.objects.filter(patient=patient, status='ACTIVE').select_related('room').first()
    return a.room.room_number if a and a.room else None


def _vital_summary(patient):
    from patients.mobile_nurse_api import _hospitalization_start
    qs = patient.vital_signs.all()
    start = _hospitalization_start(patient)
    if start:
        qs = qs.filter(recorded_at__gte=start)
    v = qs.order_by('-recorded_at').first()
    if not v:
        return None
    return {
        'heart_rate': v.heart_rate, 'spo2': v.spo2,
        'temperature': float(v.temperature) if v.temperature is not None else None,
        'systolic': v.systolic_pressure, 'diastolic': v.diastolic_pressure,
        'status': v.status, 'recorded_at': v.recorded_at.isoformat(),
    }


@api_view(['GET'])
@permission_classes([AllowAny])
def doctor_patients(request):
    """Pacientes hospitalizados del doctor + pacientes de las citas de hoy."""
    user, staff, err = _require_doctor(request)
    if err:
        return err
    from rooms.models import RoomAllotment
    from appointments.models import Appointment

    result = []
    seen = set()

    # Hospitalizados (tratante o de piso)
    allots = RoomAllotment.objects.filter(status='ACTIVE').filter(
        Q(attending_doctor=staff) | Q(floor_doctor=staff)
    ).select_related('patient', 'room')
    for a in allots:
        p = a.patient
        if p.id in seen:
            continue
        seen.add(p.id)
        result.append({
            'id': p.id, 'nombre': p.first_name, 'apellido': p.last_name,
            'cedula': p.identity_document,
            'habitacion': a.room.room_number if a.room else None,
            'tipo': 'hospitalizado',
            'ultimo_vital': _vital_summary(p),
        })

    # Pacientes de citas de hoy
    today = date.today()
    appts = Appointment.objects.filter(
        doctor=staff, start_at__date=today
    ).select_related('patient').order_by('start_at')
    for ap in appts:
        p = ap.patient
        if p.id in seen:
            continue
        seen.add(p.id)
        result.append({
            'id': p.id, 'nombre': p.first_name, 'apellido': p.last_name,
            'cedula': p.identity_document, 'habitacion': None,
            'tipo': 'cita', 'hora': ap.start_at.strftime('%H:%M'),
            'ultimo_vital': _vital_summary(p),
        })

    return Response({'count': len(result), 'patients': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def doctor_agenda(request):
    """Citas de hoy del doctor."""
    user, staff, err = _require_doctor(request)
    if err:
        return err
    from appointments.models import Appointment
    today = date.today()
    appts = Appointment.objects.filter(
        doctor=staff, start_at__date=today
    ).select_related('patient').order_by('start_at')
    data = [{
        'id': ap.id,
        'hora': ap.start_at.strftime('%H:%M'),
        'paciente': f"{ap.patient.first_name} {ap.patient.last_name}",
        'patient_id': ap.patient_id,
        'motivo': ap.reason or '',
        'estado': ap.get_status_display(),
        'status': ap.status,
    } for ap in appts]
    return Response({'fecha': today.isoformat(), 'count': len(data), 'citas': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def doctor_patient_detail(request, patient_id):
    """Detalle + tendencia de los ultimos signos vitales + notas recientes."""
    user, staff, err = _require_doctor(request)
    if err:
        return err
    from patients.models import Patient
    try:
        p = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return Response({'error': 'Paciente no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    from patients.mobile_nurse_api import _hospitalization_start
    _vqs = p.vital_signs.all()
    _vstart = _hospitalization_start(p)
    if _vstart:
        _vqs = _vqs.filter(recorded_at__gte=_vstart)
    vitals = [{
        'heart_rate': v.heart_rate, 'spo2': v.spo2,
        'temperature': float(v.temperature) if v.temperature is not None else None,
        'systolic': v.systolic_pressure, 'diastolic': v.diastolic_pressure,
        'status': v.status, 'recorded_at': v.recorded_at.isoformat(),
    } for v in _vqs.order_by('-recorded_at')[:10]]

    notes = [{
        'content': n.content, 'note_type': n.note_type,
        'nurse': (n.nurse.first_name if n.nurse else '-'),
        'created_at': n.created_at.isoformat(),
    } for n in p.nursing_notes.select_related('nurse').order_by('-created_at')[:10]]

    return Response({
        'id': p.id, 'nombre': p.first_name, 'apellido': p.last_name,
        'cedula': p.identity_document,
        'fecha_nacimiento': p.date_of_birth.isoformat() if p.date_of_birth else None,
        'tipo_sangre': p.blood_type, 'alergias': p.allergy_notes,
        'habitacion': _room_of(p),
        'vitales': vitals,
        'notas': notes,
    })
