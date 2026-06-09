"""
API movil de la Enfermera (FASE 4 del ROADMAP).

Reusa la misma logica que la web:
  - pacientes asignados via NursePatientAssignment (+ UnitPost)
  - registrar signos vitales (records.VitalSigns)

La enfermera JEFE (HEAD_NURSE) ve mas (todos los pacientes activos);
la clinica (NURSE) solo sus asignados.
"""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from patients.mobile_auth import get_user_from_token


def _require_nurse(request):
    """Devuelve (user, error_response). user es None si no es enfermera valida."""
    kind, obj = get_user_from_token(request)
    if kind != 'staff' or obj.role not in ('NURSE', 'HEAD_NURSE'):
        return None, Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    return obj, None


def _assigned_patient_ids(user):
    """IDs de pacientes asignados a la enfermera (igual que la web)."""
    from patients.models import NursePatientAssignment
    from departments.models import UnitPost
    from staff.models import MedicalStaff

    ids = set(
        NursePatientAssignment.objects
        .filter(nurse=user, is_active=True)
        .values_list('patient_id', flat=True)
    )
    try:
        nurse_staff = MedicalStaff.objects.get(user=user)
        post_ids = set(
            UnitPost.objects
            .filter(assigned_nurse=nurse_staff, current_patient__isnull=False)
            .values_list('current_patient_id', flat=True)
        )
        ids |= post_ids
    except MedicalStaff.DoesNotExist:
        pass
    return ids


def _shift_start():
    """Inicio del turno actual (manana 6, tarde 14, noche 22), igual que la web."""
    from datetime import datetime, timedelta
    now = datetime.now()
    h = now.hour
    if 6 <= h < 14:
        return now.replace(hour=6, minute=0, second=0, microsecond=0)
    if 14 <= h < 22:
        return now.replace(hour=14, minute=0, second=0, microsecond=0)
    if h >= 22:
        return now.replace(hour=22, minute=0, second=0, microsecond=0)
    return (now - timedelta(days=1)).replace(hour=22, minute=0, second=0, microsecond=0)


def _is_on_shift(user):
    """True si la enfermera esta en su turno (segun horario de su cargo), igual que la web."""
    from datetime import datetime
    from staff.models import MedicalStaff
    try:
        ms = MedicalStaff.objects.select_related('job_position').get(user=user)
        jp = ms.job_position
        if jp and jp.shift_start_time and jp.shift_end_time:
            now = datetime.now().time()
            start, end = jp.shift_start_time, jp.shift_end_time
            if start <= end:
                return start <= now <= end
            return now >= start or now <= end
        return True  # sin horario definido -> siempre en turno
    except MedicalStaff.DoesNotExist:
        return True


def _hospitalization_start(patient):
    """Inicio de la hospitalizacion ACTIVA (igual que la web). None si no esta hospitalizado."""
    try:
        from rooms.models import RoomAllotment
        a = RoomAllotment.objects.filter(patient=patient, status='ACTIVE').order_by('-allotment_date').first()
        return a.allotment_date if a else None
    except Exception:
        return None


def _latest_vital(patient):
    # Solo signos vitales de la estadia actual (como la web): no mostrar los
    # de hospitalizaciones anteriores ni datos viejos previos al ingreso.
    qs = patient.vital_signs.all()
    start = _hospitalization_start(patient)
    if start:
        qs = qs.filter(recorded_at__gte=start)
    v = qs.order_by('-recorded_at').first()
    if not v:
        return None
    return {
        'systolic': v.systolic_pressure,
        'diastolic': v.diastolic_pressure,
        'heart_rate': v.heart_rate,
        'spo2': v.spo2,
        'temperature': float(v.temperature) if v.temperature is not None else None,
        'respiratory_rate': v.respiratory_rate,
        'status': v.status,
        'recorded_at': v.recorded_at.isoformat(),
    }


def _patient_room(patient):
    """Numero de habitacion actual (si esta hospitalizado)."""
    from rooms.models import RoomAllotment
    alot = (
        RoomAllotment.objects
        .filter(patient=patient, status='ACTIVE')
        .select_related('room')
        .first()
    )
    return alot.room.room_number if alot and alot.room else None


def _patient_bed(patient):
    """Numero de cama actual (si esta hospitalizado)."""
    from rooms.models import RoomAllotment
    alot = RoomAllotment.objects.filter(patient=patient, status='ACTIVE').first()
    return alot.bed_number if alot and alot.bed_number else None


def _patient_location(patient):
    """Ubicacion actual: piso, cama, departamento y habitacion."""
    from rooms.models import RoomAllotment
    alot = (
        RoomAllotment.objects
        .filter(patient=patient, status='ACTIVE')
        .select_related('room', 'room__department', 'department')
        .first()
    )
    if not alot:
        return {'habitacion': None, 'cama': None, 'piso': None, 'departamento': None}
    dept = alot.department or (alot.room.department if alot.room else None)
    return {
        'habitacion': alot.room.room_number if alot.room else None,
        'cama': alot.bed_number,
        'piso': alot.room.floor if alot.room else None,
        'departamento': dept.name if dept else None,
    }


@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_patients(request):
    """Lista de pacientes asignados a la enfermera."""
    user, err = _require_nurse(request)
    if err:
        return err

    from patients.models import Patient

    if user.role == 'HEAD_NURSE':
        # La jefe ve todos los pacientes hospitalizados activos
        from rooms.models import RoomAllotment
        ids = set(
            RoomAllotment.objects.filter(status='ACTIVE').values_list('patient_id', flat=True)
        )
    else:
        ids = _assigned_patient_ids(user)

    patients = (
        Patient.objects
        .filter(id__in=ids, is_active=True)
        .order_by('first_name', 'last_name')
    )

    data = []
    for p in patients:
        foto = None
        try:
            if p.photo:
                foto = request.build_absolute_uri(p.photo.url)
        except Exception:
            foto = None
        data.append({
            'id': p.id,
            'nombre': p.first_name,
            'apellido': p.last_name,
            'cedula': p.identity_document,
            'foto': foto,
            'habitacion': _patient_room(p),
            'ultimo_vital': _latest_vital(p),
        })
    return Response({'role': user.role, 'count': len(data), 'patients': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_patient_detail(request, patient_id):
    """Detalle del paciente: datos + ultimos vitales."""
    user, err = _require_nurse(request)
    if err:
        return err

    from patients.models import Patient
    try:
        p = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return Response({'error': 'Paciente no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    # Edad
    edad = None
    if p.date_of_birth:
        from datetime import date
        today = date.today()
        edad = today.year - p.date_of_birth.year - (
            (today.month, today.day) < (p.date_of_birth.month, p.date_of_birth.day)
        )

    # Medicamentos del INGRESO ACTUAL (igual que la web): solo prescripciones
    # del room_allotment activo. Si no esta hospitalizado, las activas.
    medicamentos = []
    try:
        from ui.models import Prescription
        from rooms.models import RoomAllotment
        _alot = RoomAllotment.objects.filter(patient=p, status='ACTIVE').first()
        if _alot:
            presc = Prescription.objects.filter(patient=p, room_allotment=_alot, is_active=True).prefetch_related('medications').order_by('-date')
        else:
            presc = Prescription.objects.filter(patient=p, is_active=True).prefetch_related('medications').order_by('-date')[:5]
        for pr in presc:
            doc = ''
            if getattr(pr, 'doctor', None) and pr.doctor.user:
                doc = f"Dr. {pr.doctor.user.first_name} {pr.doctor.user.last_name}".strip()
            for m in pr.medications.all():
                medicamentos.append({
                    'nombre': m.name,
                    'dosis': m.dosage,
                    'frecuencia': m.get_frequency_display() if hasattr(m, 'get_frequency_display') else m.frequency,
                    'via': m.get_route_display() if hasattr(m, 'get_route_display') else m.route,
                    'doctor': doc,
                })
        medicamentos = medicamentos[:15]
    except Exception:
        medicamentos = []

    # Cirugias del paciente
    cirugias = []
    try:
        from surgery.models import Surgery
        for s in Surgery.objects.filter(patient=p).select_related(
            'surgeon__user', 'anesthesiologist__user', 'operating_room'
        ).order_by('-scheduled_date')[:10]:
            def _docname(ms):
                if ms and ms.user:
                    return f"{ms.user.first_name} {ms.user.last_name}".strip() or ms.user.username
                return None
            cirugias.append({
                'procedimiento': s.procedure_name,
                'fecha': s.scheduled_date.isoformat() if s.scheduled_date else None,
                'cirujano': _docname(s.surgeon),
                'anestesiologo': _docname(s.anesthesiologist),
                'quirofano': s.operating_room.name if s.operating_room else None,
                'estado': s.get_status_display(),
                'postop': s.postop_notes or '',
            })
    except Exception:
        cirugias = []

    foto = None
    try:
        if p.photo:
            foto = request.build_absolute_uri(p.photo.url)
    except Exception:
        foto = None

    return Response({
        'id': p.id,
        'codigo': f"PAC{p.id:04d}",
        'foto': foto,
        'nombre': p.first_name,
        'apellido': p.last_name,
        'cedula': p.identity_document,
        'fecha_nacimiento': p.date_of_birth.isoformat() if p.date_of_birth else None,
        'edad': edad,
        'genero': p.get_gender_display() if p.gender else None,
        'activo': p.is_active,
        'estado_medico': p.get_medical_status_display() if p.medical_status else None,
        # Personal
        'telefono': p.phone,
        'email': p.email,
        'direccion': p.address,
        # Medica
        'tipo_sangre': p.blood_type,
        'alergias': p.allergy_notes,
        'condiciones': p.medical_history,
        'doctor_principal': p.primary_doctor,
        # Contacto de emergencia
        'emergencia_nombre': p.emergency_contact_name or p.emergency_contact,
        'emergencia_relacion': p.emergency_contact_relationship,
        'emergencia_telefono': p.emergency_contact_phone,
        # Fechas
        'registrado': p.created_at.date().isoformat() if p.created_at else None,
        'actualizado': p.updated_at.date().isoformat() if p.updated_at else None,
        # Otros (para las pantallas de accion)
        'habitacion': _patient_room(p),
        'ultimo_vital': _latest_vital(p),
        'medicamentos': medicamentos,
        'cirugias': cirugias,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_record_vitals(request):
    """
    Registra signos vitales de un paciente.

    Body: { patient_id, systolic, diastolic, heart_rate, spo2, temperature,
            respiratory_rate, notes }
    """
    user, err = _require_nurse(request)
    if err:
        return err

    from patients.models import Patient
    from records.models import VitalSigns

    patient_id = request.data.get('patient_id')
    try:
        patient = Patient.objects.get(id=patient_id)
    except (Patient.DoesNotExist, ValueError, TypeError):
        return Response({'error': 'Paciente no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    def _num(key):
        val = request.data.get(key)
        if val in (None, ''):
            return None
        try:
            return val
        except (ValueError, TypeError):
            return None

    vital = VitalSigns.objects.create(
        patient=patient,
        recorded_by=user,
        systolic_pressure=_num('systolic'),
        diastolic_pressure=_num('diastolic'),
        heart_rate=_num('heart_rate'),
        spo2=_num('spo2'),
        temperature=_num('temperature'),
        respiratory_rate=_num('respiratory_rate'),
        notes=request.data.get('notes', '') or '',
        room_number=_patient_room(patient) or '',
    )
    return Response({'success': True, 'id': vital.id, 'status': vital.status})


# ===================== TAREAS =====================

@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def nurse_tasks(request):
    """GET: mis tareas. POST: crear tarea (me la asigno yo misma)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import NurseTask

    if request.method == 'POST':
        title = (request.data.get('title') or '').strip()
        if not title:
            return Response({'error': 'El titulo es requerido'}, status=status.HTTP_400_BAD_REQUEST)
        status_val = request.data.get('status') or 'todo'
        if status_val not in ('todo', 'in_progress', 'completed'):
            status_val = 'todo'
        # Fecha limite (YYYY-MM-DD)
        due = None
        _d = (request.data.get('due_date') or '').strip()
        if _d:
            try:
                from datetime import datetime
                due = datetime.strptime(_d, '%Y-%m-%d').date()
            except ValueError:
                due = None
        # Paciente opcional (debe estar asignado a la enfermera)
        patient_obj = None
        _pid = request.data.get('patient_id')
        if _pid:
            from patients.models import Patient
            allowed = _assigned_patient_ids(user)
            if int(_pid) in allowed:
                patient_obj = Patient.objects.filter(id=_pid).first()
        from django.utils import timezone
        task = NurseTask.objects.create(
            title=title,
            description=request.data.get('description', '') or '',
            priority=request.data.get('priority', 'medium'),
            status=status_val,
            due_date=due,
            patient=patient_obj,
            assigned_to=user,
            created_by=user,
            completed_at=timezone.now() if status_val == 'completed' else None,
        )
        return Response({'success': True, 'id': task.id})

    from django.db.models import Case, When, IntegerField
    status_order = Case(When(status='in_progress', then=0), When(status='todo', then=1),
                        When(status='completed', then=2), default=3, output_field=IntegerField())
    prio_order = Case(When(priority='high', then=0), When(priority='medium', then=1),
                      When(priority='low', then=2), default=3, output_field=IntegerField())
    tasks = (NurseTask.objects.filter(assigned_to=user).select_related('patient')
             .annotate(_so=status_order, _po=prio_order).order_by('_so', '_po', 'due_date', '-id'))
    prio_lbl = {'high': 'Alta', 'medium': 'Media', 'low': 'Baja'}
    st_lbl = {'todo': 'Por Hacer', 'in_progress': 'En Curso', 'completed': 'Completado'}
    data = [{
        'id': t.id,
        'title': t.title,
        'description': t.description,
        'status': t.status,
        'status_label': st_lbl.get(t.status, t.status),
        'priority': t.priority,
        'priority_label': prio_lbl.get(t.priority, t.priority),
        'due_date': t.due_date.isoformat() if t.due_date else None,
        'patient': (f"{t.patient.first_name} {t.patient.last_name}" if t.patient else None),
        'patient_id': t.patient_id,
    } for t in tasks]
    pendientes = sum(1 for t in data if t['status'] in ('todo', 'in_progress'))
    completadas = sum(1 for t in data if t['status'] == 'completed')
    return Response({'count': len(data), 'tasks': data, 'pendientes': pendientes, 'completadas': completadas})


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_task_toggle(request, task_id):
    """Marca/desmarca una tarea como completada."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import NurseTask
    try:
        task = NurseTask.objects.get(id=task_id, assigned_to=user)
    except NurseTask.DoesNotExist:
        return Response({'error': 'Tarea no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    # Cicla los 3 estados como la web: todo -> in_progress -> completed -> todo
    from django.utils import timezone
    nxt = {'todo': 'in_progress', 'in_progress': 'completed', 'completed': 'todo'}
    new_status = request.data.get('status') or nxt.get(task.status, 'completed')
    task.status = new_status
    task.completed_at = timezone.now() if new_status == 'completed' else None
    task.save(update_fields=['status', 'completed_at'])
    return Response({'success': True, 'status': task.status})


# ===================== NOTAS DE ENFERMERIA =====================

@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def nurse_notes(request, patient_id):
    """GET: notas del paciente. POST: crear nota."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import Patient, NursingNote
    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return Response({'error': 'Paciente no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    on_shift = _is_on_shift(user)

    if request.method == 'POST':
        if not on_shift:
            return Response({'error': 'Solo puedes agregar notas mientras estes en tu turno.'}, status=status.HTTP_403_FORBIDDEN)
        content = (request.data.get('content') or '').strip()
        if not content:
            return Response({'error': 'El contenido es requerido'}, status=status.HTTP_400_BAD_REQUEST)
        note = NursingNote.objects.create(
            patient=patient,
            nurse=user,
            note_type=request.data.get('note_type', 'evolucion'),
            content=content,
        )
        return Response({'success': True, 'id': note.id})

    # Solo notas de la hospitalizacion actual (como la web), ultimas 30
    notes_qs = patient.nursing_notes.select_related('nurse')
    _hs = _hospitalization_start(patient)
    if _hs:
        notes_qs = notes_qs.filter(created_at__gte=_hs)
    notes = notes_qs.order_by('-created_at')[:30]
    data = [{
        'id': nt.id,
        'note_type': nt.note_type,
        'tipo': nt.get_note_type_display() if hasattr(nt, 'get_note_type_display') else nt.note_type,
        'content': nt.content,
        'nurse': ((nt.nurse.get_full_name() or nt.nurse.username) if nt.nurse else 'Enfermeria'),
        'created_at': nt.created_at.isoformat(),
        # Solo puede editar/borrar sus propias notas y estando en turno
        'can_edit': bool(nt.nurse_id == user.id and on_shift),
    } for nt in notes]

    # Notas de cirugia del paciente (preop/intraop/postop/anestesia), como la web
    cirugia_notas = []
    try:
        from surgery.models import Surgery
        from django.db.models import Q as _Q
        sx = (Surgery.objects.filter(patient=patient)
              .filter(_Q(postop_notes__isnull=False) & ~_Q(postop_notes='') |
                      _Q(intraop_notes__isnull=False) & ~_Q(intraop_notes='') |
                      _Q(anesthesia_notes__isnull=False) & ~_Q(anesthesia_notes='') |
                      _Q(preop_notes__isnull=False) & ~_Q(preop_notes='')))
        # Solo cirugias de la hospitalizacion actual (este ingreso)
        if _hs:
            sx = sx.filter(scheduled_date__gte=_hs.date())
        sx = sx.select_related('surgeon__user').order_by('-scheduled_date')[:20]
        for s in sx:
            secciones = []
            if (s.preop_notes or '').strip():
                secciones.append({'titulo': 'Preoperatorio', 'texto': s.preop_notes})
            if (s.intraop_notes or '').strip():
                secciones.append({'titulo': 'Intraoperatorio', 'texto': s.intraop_notes})
            if (s.anesthesia_notes or '').strip():
                secciones.append({'titulo': 'Anestesia', 'texto': s.anesthesia_notes})
            if (s.postop_notes or '').strip():
                secciones.append({'titulo': 'Postoperatorio', 'texto': s.postop_notes})
            cirujano = ''
            if s.surgeon and s.surgeon.user:
                cirujano = f"Dr. {s.surgeon.user.first_name} {s.surgeon.user.last_name}".strip()
            cirugia_notas.append({
                'procedimiento': s.procedure_name,
                'fecha': s.scheduled_date.isoformat() if s.scheduled_date else None,
                'cirujano': cirujano,
                'secciones': secciones,
            })
    except Exception:
        cirugia_notas = []

    return Response({'count': len(data), 'notes': data, 'cirugia_notas': cirugia_notas, 'on_shift': on_shift})


# ===================== PLAN DE CUIDADO =====================

@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_care_plan(request, patient_id):
    """Lista los items del plan de cuidado del paciente."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import Patient, CarePlan
    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return Response({'error': 'Paciente no encontrado'}, status=status.HTTP_404_NOT_FOUND)
    prio_label = {'high': 'Alta', 'medium': 'Media', 'low': 'Baja'}
    shift_start = _shift_start()
    items = (CarePlan.objects.filter(patient=patient)
             .select_related('completed_by')
             .order_by('-priority', 'scheduled_time', 'created_at'))
    data = []
    for it in items:
        cb_name = ''
        if it.completed_by:
            cb_name = it.completed_by.get_full_name() or it.completed_by.username
        # Solo puedes desmarcar lo que TU marcaste en el turno actual (igual que la web)
        can_uncheck = bool(
            it.is_completed and it.completed_by_id == user.id
            and it.completed_at and it.completed_at >= shift_start
        )
        data.append({
            'id': it.id,
            'title': it.title,
            'description': it.description,
            'priority': prio_label.get(it.priority, ''),
            'scheduled_time': it.scheduled_time.strftime('%H:%M') if it.scheduled_time else None,
            'is_completed': it.is_completed,
            'completed_by': cb_name,
            'completed_at': it.completed_at.strftime('%d/%m %H:%M') if it.completed_at else '',
            'can_uncheck': can_uncheck,
        })
    return Response({'count': len(data), 'items': data})


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_care_plan_toggle(request, item_id):
    """Marca/desmarca un item del plan de cuidado."""
    user, err = _require_nurse(request)
    if err:
        return err
    from django.utils import timezone
    from patients.models import CarePlan
    try:
        item = CarePlan.objects.get(id=item_id)
    except CarePlan.DoesNotExist:
        return Response({'error': 'Item no encontrado'}, status=status.HTTP_404_NOT_FOUND)

    if item.is_completed:
        # Desmarcar: solo si TU lo marcaste en el turno actual (igual que la web)
        if not (item.completed_by_id == user.id and item.completed_at and item.completed_at >= _shift_start()):
            return Response(
                {'success': False, 'error': 'No puedes desmarcar un cuidado completado por otra enfermera.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        item.is_completed = False
        item.completed_by = None
        item.completed_at = None
        item.save(update_fields=['is_completed', 'completed_by', 'completed_at'])
    else:
        item.is_completed = True
        item.completed_by = user
        item.completed_at = timezone.now()
        item.save(update_fields=['is_completed', 'completed_by', 'completed_at'])
    return Response({'success': True, 'is_completed': item.is_completed})


# ===================== ALERTAS =====================

@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_alerts(request):
    """Pacientes asignados con ultimos signos vitales en estado WARNING/CRITICAL."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import Patient

    if user.role == 'HEAD_NURSE':
        from rooms.models import RoomAllotment
        ids = set(RoomAllotment.objects.filter(status='ACTIVE').values_list('patient_id', flat=True))
    else:
        ids = _assigned_patient_ids(user)

    alerts = []
    for p in Patient.objects.filter(id__in=ids, is_active=True):
        v = _latest_vital(p)
        if v and v.get('status') in ('WARNING', 'CRITICAL'):
            alerts.append({
                'id': p.id,
                'nombre': p.first_name,
                'apellido': p.last_name,
                'habitacion': _patient_room(p),
                'ultimo_vital': v,
            })
    # criticos primero
    alerts.sort(key=lambda a: 0 if a['ultimo_vital']['status'] == 'CRITICAL' else 1)
    return Response({'count': len(alerts), 'alerts': alerts})


@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_crisis(request):
    """Crisis activas y recientes de los pacientes asignados (la app suena/vibra)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from django.utils import timezone
    from datetime import timedelta
    from patients.models import PatientCrisis

    if user.role == 'HEAD_NURSE':
        from rooms.models import RoomAllotment
        ids = set(RoomAllotment.objects.filter(status='ACTIVE').values_list('patient_id', flat=True))
    else:
        ids = _assigned_patient_ids(user)

    since = timezone.now() - timedelta(minutes=3)
    qs = (PatientCrisis.objects
          .filter(patient_id__in=ids, active=True, created_at__gte=since)
          .select_related('patient')
          .order_by('-created_at'))
    crises = []
    for c in qs:
        loc = _patient_location(c.patient)
        crises.append({
            'id': c.id,
            'patient_id': c.patient_id,
            'nombre': c.patient.first_name,
            'apellido': c.patient.last_name,
            'habitacion': loc['habitacion'],
            'cama': loc['cama'],
            'piso': loc['piso'],
            'departamento': loc['departamento'],
            'mensaje': c.message,
            'created_at': c.created_at.isoformat(),
        })
    return Response({'count': len(crises), 'crises': crises})


# ===================== RONDAS =====================

@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_rounds(request):
    """Lista de pacientes asignados con el progreso de su plan de cuidado (ronda)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import Patient, CarePlan

    if user.role == 'HEAD_NURSE':
        from rooms.models import RoomAllotment
        ids = set(RoomAllotment.objects.filter(status='ACTIVE').values_list('patient_id', flat=True))
    else:
        ids = _assigned_patient_ids(user)

    data = []
    for p in Patient.objects.filter(id__in=ids, is_active=True).order_by('first_name', 'last_name'):
        total = CarePlan.objects.filter(patient=p).count()
        done = CarePlan.objects.filter(patient=p, is_completed=True).count()
        if total > 0 and done == total:
            estado = 'completado'
        elif done > 0:
            estado = 'en-curso'
        else:
            estado = 'pendiente'
        v = _latest_vital(p)
        # Condicion (3 categorias, igual que la web): UCI->Critico, Observacion->Observacion, resto->Estable
        if p.medical_status == 'ICU':
            condicion = 'Critico'
        elif p.medical_status == 'OBSERVATION':
            condicion = 'Observacion'
        else:
            condicion = 'Estable'
        foto = None
        try:
            if p.photo:
                foto = request.build_absolute_uri(p.photo.url)
        except Exception:
            foto = None
        data.append({
            'id': p.id,
            'nombre': p.first_name,
            'apellido': p.last_name,
            'foto': foto,
            'condicion': condicion,
            'habitacion': _patient_room(p),
            'cama': _patient_bed(p),
            'total_tareas': total,
            'completadas': done,
            'estado': estado,
            'vital_status': v.get('status') if v else None,
        })
    # pendientes primero
    order = {'pendiente': 0, 'en-curso': 1, 'completado': 2}
    data.sort(key=lambda x: order.get(x['estado'], 3))

    # Resumen GLOBAL de la ronda (todos los pacientes asignados, no uno solo)
    total_pac = len(data)
    completados = len([x for x in data if x['estado'] == 'completado'])
    # Ronda completa = sin cuidados pendientes en NINGUN paciente asignado (igual que la web)
    pendientes_cuidado = CarePlan.objects.filter(patient_id__in=ids, is_completed=False).exists()
    rounds_complete = total_pac > 0 and not pendientes_cuidado
    from datetime import datetime
    h = datetime.now().hour
    if 6 <= h < 14:
        turno_nombre, horario = 'Turno Manana', '06:00 - 14:00'
    elif 14 <= h < 22:
        turno_nombre, horario = 'Turno Tarde', '14:00 - 22:00'
    else:
        turno_nombre, horario = 'Turno Noche', '22:00 - 06:00'

    resumen = {
        'total_pacientes': total_pac,
        'completados': completados,
        'progreso': int((completados / total_pac * 100) if total_pac else 0),
        'ronda_completa': rounds_complete,
        'ronda_activa': total_pac > 0 and not rounds_complete,
        'turno_nombre': turno_nombre,
        'horario': horario,
    }
    return Response({'count': len(data), 'patients': data, 'resumen': resumen})


# ===================== ENTREGAR / RECIBIR TURNO + FINALIZAR RONDA =====================

def _current_shift_type():
    from staff.models import WorkShiftType
    from datetime import datetime
    h = datetime.now().hour
    if 6 <= h < 14:
        return WorkShiftType.MORNING
    if 14 <= h < 22:
        return WorkShiftType.EVENING
    return WorkShiftType.NIGHT


@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_handover_options(request):
    """Enfermeras a las que puedo entregar el turno (mismo depto, piso y categoria, como la web)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from staff.models import MedicalStaff, WorkShiftType
    from patients.models import NursePatientAssignment
    from ui.views import _nurse_handover_category

    me = MedicalStaff.objects.filter(user=user).select_related('job_position__department').first()
    department = me.job_position.department if me and me.job_position else None
    my_floor = me.job_position.floor if me and me.job_position else None
    my_category = _nurse_handover_category(me) if me else 'clinica'
    category_label = {'jefe': 'Enfermera Jefe', 'reception': 'Recepcion', 'clinica': 'Clinica'}.get(my_category, 'Clinica')
    shift_type = _current_shift_type()

    nurses = []
    if department:
        others = (MedicalStaff.objects
                  .filter(job_position__department=department, staff_type='NURSE', is_active=True)
                  .exclude(user=user).select_related('user', 'job_position'))
        if my_floor is not None:
            others = others.filter(job_position__floor=my_floor)
        for n in others[:50]:
            if _nurse_handover_category(n) != my_category:
                continue
            n_shift = n.work_shift_type or WorkShiftType.ROTATING
            available = True if n_shift == WorkShiftType.ROTATING else (n_shift != shift_type)
            name = n.user.get_full_name() if n.user else f"{n.first_name} {n.last_name}"
            label = category_label
            n_floor = n.job_position.floor if n.job_position else None
            if n_floor is not None:
                label += f' · Piso {n_floor}'
            nurses.append({
                'nurse_id': n.user_id,
                'nombre': name.strip() or (n.user.username if n.user else ''),
                'initials': ''.join([w[0].upper() for w in name.split()[:2]]) or '?',
                'turno': label,
                'disponible': available,
            })

    my_count = NursePatientAssignment.objects.filter(nurse=user, is_active=True).count()
    return Response({
        'nurses': nurses,
        'mis_pacientes': my_count,
        'categoria': category_label,
        'departamento': department.name if department else '',
        'piso': my_floor,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_handover_create(request):
    """Crear solicitud de entrega de turno a otra enfermera."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import NursePatientAssignment, CarePlan, ShiftHandover
    from users.models import User
    target = User.objects.filter(id=request.data.get('nurse_id')).first()
    if not target:
        return Response({'success': False, 'error': 'Selecciona una enfermera valida'}, status=status.HTTP_404_NOT_FOUND)

    my = NursePatientAssignment.objects.filter(nurse=user, is_active=True)
    if not my.exists():
        return Response({'success': False, 'error': 'No tienes pacientes asignados para entregar.'}, status=status.HTTP_400_BAD_REQUEST)
    patient_ids = list(my.values_list('patient_id', flat=True))
    if CarePlan.objects.filter(patient_id__in=patient_ids, is_completed=False).exists():
        return Response({'success': False, 'error': 'Debes finalizar tu ronda antes de entregar el turno (tienes cuidados pendientes).'}, status=status.HTTP_400_BAD_REQUEST)

    ShiftHandover.objects.filter(from_nurse=user, status=ShiftHandover.STATUS_PENDING).update(status=ShiftHandover.STATUS_CANCELLED)
    ShiftHandover.objects.create(from_nurse=user, to_nurse=target, status=ShiftHandover.STATUS_PENDING, patient_count=len(patient_ids))
    try:
        from ui.models import Notification, NotificationType
        Notification.create_notification(
            user=target, title='Solicitud de entrega de turno',
            message=f'{(user.get_full_name() or user.username)} quiere entregarte el turno ({len(patient_ids)} paciente(s)).',
            notification_type=NotificationType.PATIENT, icon='users', link='/enfermera/rondas/')
    except Exception:
        pass
    return Response({'success': True})


@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_handover_incoming(request):
    """Solicitudes de entrega pendientes hacia mi."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import ShiftHandover
    hs = ShiftHandover.objects.filter(to_nurse=user, status=ShiftHandover.STATUS_PENDING).select_related('from_nurse')
    data = [{
        'id': h.id,
        'from_name': (h.from_nurse.get_full_name() or h.from_nurse.username) if h.from_nurse else 'Enfermera',
        'patient_count': h.patient_count,
    } for h in hs]
    # Solicitud que YO envie y sigue pendiente (para mostrar "esperando aceptacion")
    sent = (ShiftHandover.objects
            .filter(from_nurse=user, status=ShiftHandover.STATUS_PENDING)
            .select_related('to_nurse').order_by('-created_at').first())
    enviada = None
    if sent:
        enviada = {
            'id': sent.id,
            'to_name': (sent.to_nurse.get_full_name() or sent.to_nurse.username) if sent.to_nurse else 'Enfermera',
            'patient_count': sent.patient_count,
        }
    return Response({'count': len(data), 'handovers': data, 'enviada': enviada})


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_handover_respond(request):
    """Aceptar (recibir) o rechazar una entrega de turno."""
    user, err = _require_nurse(request)
    if err:
        return err
    from django.utils import timezone
    from patients.models import NursePatientAssignment, ShiftHandover
    action = request.data.get('action')
    h = ShiftHandover.objects.filter(pk=request.data.get('handover_id'), to_nurse=user, status=ShiftHandover.STATUS_PENDING).first()
    if not h:
        return Response({'success': False, 'error': 'Solicitud no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    if action == 'reject':
        h.status = ShiftHandover.STATUS_REJECTED
        h.responded_at = timezone.now()
        h.save(update_fields=['status', 'responded_at'])
        return Response({'success': True, 'rejected': True})

    pids = list(NursePatientAssignment.objects.filter(nurse=h.from_nurse, is_active=True).values_list('patient_id', flat=True))
    for pid in pids:
        NursePatientAssignment.objects.filter(nurse=user, patient_id=pid).delete()
        NursePatientAssignment.objects.filter(nurse=h.from_nurse, patient_id=pid).delete()
        NursePatientAssignment.objects.create(nurse=user, patient_id=pid, is_active=True)
    h.status = ShiftHandover.STATUS_ACCEPTED
    h.responded_at = timezone.now()
    h.patient_count = len(pids)
    h.save(update_fields=['status', 'responded_at', 'patient_count'])
    return Response({'success': True, 'accepted': True, 'transferred': len(pids)})


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_finish_round(request, patient_id):
    """Finalizar la ronda de un paciente: marca todos sus cuidados como completados."""
    user, err = _require_nurse(request)
    if err:
        return err
    from django.utils import timezone
    from patients.models import CarePlan
    qs = CarePlan.objects.filter(patient_id=patient_id, is_completed=False)
    qs.update(is_completed=True, completed_by=user, completed_at=timezone.now())
    return Response({'success': True})


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_handover_cancel(request):
    """Cancela la solicitud de entrega de turno que YO envie (sigue pendiente)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import ShiftHandover
    ShiftHandover.objects.filter(from_nurse=user, status=ShiftHandover.STATUS_PENDING).update(status=ShiftHandover.STATUS_CANCELLED)
    return Response({'success': True})


@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_meds_patients(request):
    """Lista de pacientes asignados con su numero de medicamentos (como la web)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import Patient
    from ui.models import Prescription
    from rooms.models import RoomAllotment

    if user.role == 'HEAD_NURSE':
        ids = set(RoomAllotment.objects.filter(status='ACTIVE').values_list('patient_id', flat=True))
    else:
        ids = _assigned_patient_ids(user)

    data = []
    for p in Patient.objects.filter(id__in=ids, is_active=True).order_by('last_name', 'first_name'):
        alot = RoomAllotment.objects.filter(patient=p, status='ACTIVE').select_related('room').first()
        if alot:
            rx = Prescription.objects.filter(patient=p, room_allotment=alot, is_active=True).prefetch_related('medications')
        else:
            rx = Prescription.objects.filter(patient=p, is_active=True).prefetch_related('medications')
        med_count = sum(r.medications.count() for r in rx)
        foto = None
        try:
            if p.photo:
                foto = request.build_absolute_uri(p.photo.url)
        except Exception:
            foto = None
        data.append({
            'id': p.id,
            'nombre': p.first_name,
            'apellido': p.last_name,
            'foto': foto,
            'habitacion': _patient_room(p),
            'med_count': med_count,
        })
    return Response({'count': len(data), 'patients': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def nurse_notes_overview(request):
    """Resumen de notas (como la web): stats + lista de pacientes con planes y ultima nota."""
    user, err = _require_nurse(request)
    if err:
        return err
    from datetime import date
    from patients.models import Patient, CarePlan, NursingNote
    from rooms.models import RoomAllotment

    if user.role == 'HEAD_NURSE':
        ids = set(RoomAllotment.objects.filter(status='ACTIVE').values_list('patient_id', flat=True))
    else:
        ids = _assigned_patient_ids(user)

    notas_hoy = NursingNote.objects.filter(nurse=user, created_at__date=date.today()).count()
    plan_completado = CarePlan.objects.filter(patient_id__in=ids, is_completed=True).count()
    plan_pendiente = CarePlan.objects.filter(patient_id__in=ids, is_completed=False).count()

    data = []
    for p in Patient.objects.filter(id__in=ids, is_active=True).order_by('first_name', 'last_name'):
        edad = None
        if p.date_of_birth:
            t = date.today()
            edad = t.year - p.date_of_birth.year - ((t.month, t.day) < (p.date_of_birth.month, p.date_of_birth.day))
        nq = NursingNote.objects.filter(patient=p)
        hs = _hospitalization_start(p)
        if hs:
            nq = nq.filter(created_at__gte=hs)
        last = nq.order_by('-created_at').first()
        foto = None
        try:
            if p.photo:
                foto = request.build_absolute_uri(p.photo.url)
        except Exception:
            foto = None
        data.append({
            'id': p.id,
            'nombre': p.first_name,
            'apellido': p.last_name,
            'foto': foto,
            'edad': edad,
            'genero': ('M' if p.gender == 'M' else 'F' if p.gender == 'F' else None),
            'habitacion': _patient_room(p),
            'planes': CarePlan.objects.filter(patient=p).count(),
            'ultima_nota': (last.created_at.strftime('%d/%m/%Y %H:%M') if last else None),
            'notas_count': nq.count(),
        })
    return Response({
        'stats': {
            'notas_hoy': notas_hoy,
            'plan_completado': plan_completado,
            'plan_pendiente': plan_pendiente,
            'pacientes': len(ids),
        },
        'patients': data,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_note_edit(request, note_id):
    """Edita una nota (solo la propia y estando en turno)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import NursingNote
    note = NursingNote.objects.filter(id=note_id).first()
    if not note:
        return Response({'error': 'Nota no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    if note.nurse_id != user.id:
        return Response({'error': 'Solo puedes editar tus propias notas.'}, status=status.HTTP_403_FORBIDDEN)
    if not _is_on_shift(user):
        return Response({'error': 'Solo puedes editar notas mientras estes en tu turno.'}, status=status.HTTP_403_FORBIDDEN)
    content = (request.data.get('content') or '').strip()
    if not content:
        return Response({'error': 'El contenido es requerido'}, status=status.HTTP_400_BAD_REQUEST)
    note.content = content
    if request.data.get('note_type'):
        note.note_type = request.data.get('note_type')
    note.save(update_fields=['content', 'note_type'])
    return Response({'success': True})


@api_view(['POST', 'DELETE'])
@permission_classes([AllowAny])
def nurse_note_delete(request, note_id):
    """Borra una nota (solo la propia y estando en turno)."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import NursingNote
    note = NursingNote.objects.filter(id=note_id).first()
    if not note:
        return Response({'error': 'Nota no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    if note.nurse_id != user.id:
        return Response({'error': 'Solo puedes borrar tus propias notas.'}, status=status.HTTP_403_FORBIDDEN)
    if not _is_on_shift(user):
        return Response({'error': 'Solo puedes borrar notas mientras estes en tu turno.'}, status=status.HTTP_403_FORBIDDEN)
    note.delete()
    return Response({'success': True})


@api_view(['POST'])
@permission_classes([AllowAny])
def nurse_task_edit(request, task_id):
    """Edita una tarea propia."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import NurseTask, Patient
    from django.utils import timezone
    task = NurseTask.objects.filter(id=task_id, assigned_to=user).first()
    if not task:
        return Response({'error': 'Tarea no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    title = (request.data.get('title') or '').strip()
    if title:
        task.title = title
    task.description = request.data.get('description', task.description) or ''
    if request.data.get('priority'):
        task.priority = request.data.get('priority')
    sv = request.data.get('status')
    if sv in ('todo', 'in_progress', 'completed'):
        task.status = sv
        task.completed_at = timezone.now() if sv == 'completed' else None
    _d = (request.data.get('due_date') or '').strip()
    if _d:
        try:
            from datetime import datetime
            task.due_date = datetime.strptime(_d, '%Y-%m-%d').date()
        except ValueError:
            pass
    else:
        task.due_date = None
    _pid = request.data.get('patient_id')
    if _pid:
        if int(_pid) in _assigned_patient_ids(user):
            task.patient = Patient.objects.filter(id=_pid).first()
    else:
        task.patient = None
    task.save()
    return Response({'success': True})


@api_view(['POST', 'DELETE'])
@permission_classes([AllowAny])
def nurse_task_delete(request, task_id):
    """Borra una tarea propia."""
    user, err = _require_nurse(request)
    if err:
        return err
    from patients.models import NurseTask
    NurseTask.objects.filter(id=task_id, assigned_to=user).delete()
    return Response({'success': True})
