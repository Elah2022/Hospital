"""
Mobile API endpoints for the patient app.
Handles patient authentication and mobile-specific operations.
"""
from datetime import datetime, timedelta

from django.db.models import Avg
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from appointments.models import Appointment, AppointmentRequest
from patients.models import Patient, PatientNotification
from staff.models import MedicalStaff, StaffType
from ui.models import DoctorReview, Notification, NotificationType


# Default patient password for mobile app
PATIENT_DEFAULT_PASSWORD = "123"


@api_view(['POST'])
@permission_classes([AllowAny])
def patient_login(request):
    """
    Patient login using cedula (identity_document) and password.
    Default password is 123 for all patients.
    """
    cedula = request.data.get('cedula', '').strip()
    password = request.data.get('password', '').strip()

    if not cedula or not password:
        return Response(
            {'error': 'Cedula y contraseña son requeridos'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Find patient by identity document (cedula)
    try:
        patient = Patient.objects.get(identity_document=cedula)
    except Patient.DoesNotExist:
        return Response(
            {'error': 'Paciente no encontrado'},
            status=status.HTTP_404_NOT_FOUND
        )

    # Verify password (default is 123)
    if password != PATIENT_DEFAULT_PASSWORD:
        return Response(
            {'error': 'Contraseña incorrecta'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    # Create a simple token based on patient ID
    from hashlib import sha256
    import time

    token_base = f"patient_{patient.id}_{int(time.time())}"
    token = sha256(token_base.encode()).hexdigest()[:40]

    return Response({
        'token': f"patient_{patient.id}_{token[:20]}",
        'patient': {
            'id': patient.id,
            'cedula': patient.identity_document,
            'nombre': patient.first_name,
            'apellido': patient.last_name,
            'email': patient.email,
            'telefono': patient.phone,
            'fecha_nacimiento': patient.date_of_birth.isoformat() if patient.date_of_birth else None,
            'tipo_sangre': patient.blood_type,
            'direccion': patient.address,
            'foto': patient.photo.url if patient.photo else None,
        }
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def patient_logout(request):
    """Patient logout - invalidate token."""
    return Response({'message': 'Sesion cerrada correctamente'})


def get_patient_from_token(request):
    """Extract patient from custom token."""
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Token '):
        return None

    token = auth_header.replace('Token ', '')

    if token.startswith('patient_'):
        parts = token.split('_')
        if len(parts) >= 2:
            try:
                patient_id = int(parts[1])
                return Patient.objects.get(id=patient_id)
            except (ValueError, Patient.DoesNotExist):
                pass
    return None


@api_view(['GET'])
@permission_classes([AllowAny])
def patient_profile(request):
    """Get patient profile."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    total_appointments = Appointment.objects.filter(patient=patient).count()
    completed_appointments = Appointment.objects.filter(
        patient=patient,
        status='ATTENDED'
    ).count()
    ratings_given = DoctorReview.objects.filter(patient=patient).count()

    return Response({
        'id': patient.id,
        'cedula': patient.identity_document,
        'nombre': patient.first_name,
        'apellido': patient.last_name,
        'email': patient.email,
        'telefono': patient.phone,
        'fecha_nacimiento': patient.date_of_birth.isoformat() if patient.date_of_birth else None,
        'tipo_sangre': patient.blood_type,
        'direccion': patient.address,
        'alergias': patient.allergy_notes,
        'historial_medico': patient.medical_history,
        'foto': request.build_absolute_uri(patient.photo.url) if patient.photo else None,
        'total_appointments': total_appointments,
        'completed_appointments': completed_appointments,
        'ratings_given': ratings_given,
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def patient_appointments(request):
    """Get patient appointments and pending requests."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    # Citas confirmadas/atendidas
    appointments = Appointment.objects.filter(patient=patient).select_related(
        'doctor__user', 'doctor__job_position'
    ).order_by('-start_at')

    data = []
    for apt in appointments:
        doctor_name = None
        specialty = None
        if apt.doctor and apt.doctor.user:
            doctor_name = f"{apt.doctor.user.first_name} {apt.doctor.user.last_name}"
        if apt.doctor and apt.doctor.job_position:
            specialty = apt.doctor.job_position.specialty

        data.append({
            'id': apt.id,
            'date': apt.start_at.date().isoformat() if apt.start_at else None,
            'time': apt.start_at.strftime('%H:%M') if apt.start_at else None,
            'status': apt.status,
            'reason': apt.reason,
            'doctor_name': doctor_name,
            'specialty_name': specialty,
            'is_request': False,
        })

    # Solicitudes pendientes de aprobación
    pending_requests = AppointmentRequest.objects.filter(
        patient=patient,
        status='PENDING'
    ).select_related('preferred_doctor__user', 'preferred_doctor__job_position').order_by('-created_at')

    for req in pending_requests:
        doctor_name = None
        specialty = None
        if req.preferred_doctor and req.preferred_doctor.user:
            doctor_name = f"{req.preferred_doctor.user.first_name} {req.preferred_doctor.user.last_name}"
        if req.preferred_doctor and req.preferred_doctor.job_position:
            specialty = req.preferred_doctor.job_position.specialty

        data.append({
            'id': f"req_{req.id}",
            'date': req.preferred_date.isoformat() if req.preferred_date else None,
            'time': req.preferred_time.strftime('%H:%M') if req.preferred_time else None,
            'status': 'WAITING_APPROVAL',
            'reason': req.reason,
            'doctor_name': doctor_name,
            'specialty_name': specialty,
            'is_request': True,
        })

    return Response({'appointments': data})


@api_view(['POST'])
@permission_classes([AllowAny])
def patient_request_appointment(request):
    """Request a new appointment."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    doctor_id = request.data.get('doctor_id')
    date = request.data.get('date')
    time_slot = request.data.get('time')
    reason = request.data.get('reason', '')

    if not all([doctor_id, date, time_slot]):
        return Response(
            {'error': 'Doctor, fecha y hora son requeridos'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        doctor = MedicalStaff.objects.get(id=doctor_id, staff_type=StaffType.DOCTOR)
    except MedicalStaff.DoesNotExist:
        return Response(
            {'error': 'Doctor no encontrado'},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        preferred_time = datetime.strptime(time_slot, '%H:%M').time()
        appointment_request = AppointmentRequest.objects.create(
            patient=patient,
            preferred_doctor=doctor,
            preferred_date=date,
            preferred_time=preferred_time,
            reason=reason,
            status='PENDING'
        )
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Notificar al personal de recepción (ADMIN)
    patient_name = f"{patient.first_name} {patient.last_name}"
    doctor_name = f"{doctor.user.first_name} {doctor.user.last_name}" if doctor.user else "Sin asignar"

    reception_staff = MedicalStaff.objects.filter(
        staff_type=StaffType.ADMIN,
        user__isnull=False,
        user__is_active=True
    )

    for staff in reception_staff:
        if staff.user:
            Notification.objects.create(
                user=staff.user,
                title="Nueva Solicitud de Cita",
                message=f"El paciente {patient_name} solicita cita con Dr. {doctor_name} para el {date} a las {time_slot}.",
                notification_type=NotificationType.APPOINTMENT,
                icon="calendar",
                link="/nurse/appointments/"
            )

    return Response({
        'message': 'Solicitud de cita creada correctamente',
        'request_id': appointment_request.id
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([AllowAny])
def patient_cancel_appointment(request, appointment_id):
    """Cancel an appointment."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    try:
        appointment = Appointment.objects.get(id=appointment_id, patient=patient)
    except Appointment.DoesNotExist:
        return Response(
            {'error': 'Cita no encontrada'},
            status=status.HTTP_404_NOT_FOUND
        )

    if appointment.status in ['ATTENDED', 'CANCELLED']:
        return Response(
            {'error': 'Esta cita no puede ser cancelada'},
            status=status.HTTP_400_BAD_REQUEST
        )

    reason = request.data.get('reason', 'Cancelada por el paciente')
    appointment.status = 'CANCELLED'
    appointment.cancellation_reason = reason
    appointment.save()

    return Response({'message': 'Cita cancelada correctamente'})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_doctors(request):
    """Get list of doctors with their ratings."""
    doctors = MedicalStaff.objects.select_related(
        'user', 'job_position', 'job_position__department'
    ).filter(user__is_active=True, staff_type=StaffType.DOCTOR)

    data = []
    for doctor in doctors:
        avg_rating = DoctorReview.objects.filter(doctor=doctor).aggregate(
            avg=Avg('rating')
        )['avg'] or 0
        review_count = DoctorReview.objects.filter(doctor=doctor).count()

        specialty = doctor.job_position.specialty if doctor.job_position else None
        department = doctor.job_position.department.name if doctor.job_position and doctor.job_position.department else None

        data.append({
            'id': doctor.id,
            'nombre': doctor.user.first_name if doctor.user else '',
            'apellido': doctor.user.last_name if doctor.user else '',
            'especialidad': specialty,
            'departamento': department,
            'foto': doctor.photo.url if doctor.photo else None,
            'rating': round(avg_rating, 1),
            'review_count': review_count,
        })

    return Response({'doctors': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_doctor_detail(request, doctor_id):
    """Get doctor details."""
    try:
        doctor = MedicalStaff.objects.select_related(
            'user', 'job_position', 'job_position__department'
        ).get(id=doctor_id, staff_type=StaffType.DOCTOR)
    except MedicalStaff.DoesNotExist:
        return Response(
            {'error': 'Doctor no encontrado'},
            status=status.HTTP_404_NOT_FOUND
        )

    avg_rating = DoctorReview.objects.filter(doctor=doctor).aggregate(
        avg=Avg('rating')
    )['avg'] or 0
    reviews = DoctorReview.objects.filter(doctor=doctor).order_by('-created_at')[:10]

    specialty = doctor.job_position.specialty if doctor.job_position else None
    department = doctor.job_position.department.name if doctor.job_position and doctor.job_position.department else None

    return Response({
        'id': doctor.id,
        'nombre': doctor.user.first_name if doctor.user else '',
        'apellido': doctor.user.last_name if doctor.user else '',
        'especialidad': specialty,
        'departamento': department,
        'foto': doctor.photo.url if doctor.photo else None,
        'rating': round(avg_rating, 1),
        'reviews': [
            {
                'id': r.id,
                'rating': r.rating,
                'comment': r.comment,
                'date': r.created_at.isoformat(),
                'reviewer': r.reviewer_name or 'Anonimo',
            }
            for r in reviews
        ]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def get_doctor_reviews(request, doctor_id):
    """Todas las resenas de un doctor (para que el paciente las vea)."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)
    from ui.models import DoctorReview
    reviews = (
        DoctorReview.objects.filter(doctor_id=doctor_id)
        .select_related('patient')
        .order_by('-created_at')
    )
    data = []
    for r in reviews:
        pname = r.reviewer_name or (f"{r.patient.first_name} {r.patient.last_name}".strip() if r.patient else 'Paciente')
        data.append({
            'id': r.id,
            'reviewer_name': pname,
            'rating': r.rating,
            'comment': r.comment,
            'response': r.response or None,
            'helpful_count': r.helpful_count or 0,
            'created_at': r.created_at.isoformat(),
            'is_mine': bool(patient and r.patient_id == patient.id),
        })
    return Response({'reviews': data, 'count': len(data)})


@api_view(['POST'])
@permission_classes([AllowAny])
def rate_doctor(request, doctor_id):
    """Rate a doctor."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    try:
        doctor = MedicalStaff.objects.get(id=doctor_id, staff_type=StaffType.DOCTOR)
    except MedicalStaff.DoesNotExist:
        return Response(
            {'error': 'Doctor no encontrado'},
            status=status.HTTP_404_NOT_FOUND
        )

    rating = request.data.get('rating')
    comment = request.data.get('comment', '')

    if not rating or not (1 <= int(rating) <= 5):
        return Response(
            {'error': 'La calificacion debe ser entre 1 y 5'},
            status=status.HTTP_400_BAD_REQUEST
        )

    has_appointment = Appointment.objects.filter(
        patient=patient,
        doctor=doctor,
        status='ATTENDED'
    ).exists()

    if not has_appointment:
        return Response(
            {'error': 'Solo puede calificar a doctores con los que ha tenido una cita'},
            status=status.HTTP_403_FORBIDDEN
        )

    review, created = DoctorReview.objects.update_or_create(
        doctor=doctor,
        patient=patient,
        defaults={
            'rating': int(rating),
            'comment': comment,
            'reviewer_name': f"{patient.first_name} {patient.last_name}",
        }
    )

    return Response({
        'message': 'Calificacion guardada correctamente',
        'review_id': review.id
    }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([AllowAny])
def get_specialties(request):
    """Get list of specialties from JobPositions."""
    from staff.models import JobPosition

    specialties = JobPosition.objects.filter(
        staff_type=StaffType.DOCTOR
    ).values_list('specialty', flat=True).distinct()

    data = [
        {'id': idx, 'name': s}
        for idx, s in enumerate(specialties, 1) if s
    ]
    return Response({'specialties': data})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_available_slots(request):
    """Get available appointment slots for a doctor on a specific date."""
    doctor_id = request.GET.get('doctor')
    date_str = request.GET.get('date')

    if not doctor_id or not date_str:
        return Response(
            {'error': 'Doctor y fecha son requeridos'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        doctor = MedicalStaff.objects.get(id=doctor_id, staff_type=StaffType.DOCTOR)
        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except (MedicalStaff.DoesNotExist, ValueError):
        return Response(
            {'error': 'Doctor o fecha invalidos'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Get existing appointments for this doctor on this date
    existing_appointments = Appointment.objects.filter(
        doctor=doctor,
        start_at__date=target_date,
        status__in=['PENDING', 'CONFIRMED']
    )

    existing_times = set()
    for apt in existing_appointments:
        if apt.start_at:
            existing_times.add(apt.start_at.strftime('%H:%M'))

    # Generate available slots (8am to 5pm, 30 min intervals)
    slots = []
    start = datetime.strptime('08:00', '%H:%M')
    end = datetime.strptime('17:00', '%H:%M')

    current = start
    while current < end:
        time_str = current.strftime('%H:%M')
        if time_str not in existing_times:
            slots.append({
                'time': time_str,
                'available': True
            })
        current += timedelta(minutes=30)

    return Response({'slots': slots, 'date': date_str})


_WEEKDAY_CODES = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN']


def _doctor_shift(doctor):
    """Devuelve (dias_codigos[list], hora_inicio, hora_fin) del doctor segun su cargo."""
    jp = getattr(doctor, 'job_position', None)
    if not jp:
        return ([], None, None)
    dias = [d.strip().upper() for d in (jp.work_days or '').split(',') if d.strip()]
    return (dias, jp.shift_start_time, jp.shift_end_time)


def _doctor_on_shift(doctor, target_date, target_time=None):
    """True si el doctor trabaja ese dia (y opcionalmente a esa hora)."""
    dias, h_ini, h_fin = _doctor_shift(doctor)
    if dias:
        if _WEEKDAY_CODES[target_date.weekday()] not in dias:
            return False
    if target_time is not None and h_ini and h_fin:
        if h_ini <= h_fin:
            if not (h_ini <= target_time <= h_fin):
                return False
        else:  # turno que cruza medianoche
            if not (target_time >= h_ini or target_time <= h_fin):
                return False
    return True


@api_view(['GET'])
@permission_classes([AllowAny])
def check_appointment_slot(request):
    """Verifica una hora escrita: si el doctor esta en turno y si esta ocupado."""
    doctor_id = request.GET.get('doctor')
    date_str = request.GET.get('date')
    time_str = request.GET.get('time')
    if not (doctor_id and date_str and time_str):
        return Response({'error': 'Doctor, fecha y hora requeridos'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        doctor = MedicalStaff.objects.select_related('job_position').get(id=doctor_id, staff_type=StaffType.DOCTOR)
        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        target_time = datetime.strptime(time_str.strip(), '%H:%M').time()
    except (MedicalStaff.DoesNotExist, ValueError):
        return Response({'error': 'Datos invalidos. Usa el formato HH:MM (ej. 14:30).'}, status=status.HTTP_400_BAD_REQUEST)

    on_shift = _doctor_on_shift(doctor, target_date, target_time)
    dias, h_ini, h_fin = _doctor_shift(doctor)
    shift_txt = f"{h_ini.strftime('%H:%M')} - {h_fin.strftime('%H:%M')}" if (h_ini and h_fin) else None

    if not on_shift:
        reason = 'El doctor no esta en turno a esa hora.'
        if shift_txt:
            reason += f' Su turno es {shift_txt}.'
        return Response({'available': False, 'on_shift': False, 'busy': False, 'reason': reason, 'shift': shift_txt})

    # Ocupado: alguna cita en una ventana de 30 min
    dt = datetime.combine(target_date, target_time)
    busy = Appointment.objects.filter(
        doctor=doctor,
        start_at__gte=dt - timedelta(minutes=29),
        start_at__lte=dt + timedelta(minutes=29),
        status__in=['PENDING', 'CONFIRMED'],
    ).exists()
    if busy:
        return Response({'available': False, 'on_shift': True, 'busy': True,
                         'reason': 'El doctor ya esta ocupado a esa hora. Elige otra.', 'shift': shift_txt})
    return Response({'available': True, 'on_shift': True, 'busy': False,
                     'reason': 'Disponible', 'shift': shift_txt})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_hospital_settings(request):
    """Get hospital settings for mobile app (phone, hours, etc.)."""
    from ui.models import GeneralSettings

    settings = GeneralSettings.load()

    logo_url = None
    if settings.hospital_logo:
        try:
            logo_url = request.build_absolute_uri(settings.hospital_logo.url)
        except Exception:
            logo_url = None

    return Response({
        'hospital_name': settings.hospital_name,
        'hospital_logo': logo_url,
        'phone_number': settings.phone_number,
        'emergency_phone': settings.phone_number,  # Same as main phone
        'email': settings.email_address,
        'address': settings.address,
        'appointment_open_hour': settings.appointments_open_hour,
        'appointment_close_hour': settings.appointments_close_hour,
        'schedule': f"{settings.appointments_open_hour}:00 - {settings.appointments_close_hour}:00",
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def get_patient_surveys(request):
    """Get all active surveys for the patient, marking which ones are already answered."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from ui.models import Survey, SurveyResponse, SurveyStatus, SurveyQuestion

    # Get all answered surveys with their response dates and comments
    answered_surveys = SurveyResponse.objects.filter(
        patient=patient
    ).values('survey_id', 'created_at', 'rating', 'comment')
    answered_map = {r['survey_id']: r for r in answered_surveys}

    # Get all active surveys
    all_surveys = Survey.objects.filter(
        status=SurveyStatus.ACTIVE,
        target_audience__in=['PATIENTS', 'ALL']
    ).prefetch_related('questions').order_by('-created_at')

    data = []
    for survey in all_surveys:
        is_answered = survey.id in answered_map
        response_info = answered_map.get(survey.id)

        # Get questions for this survey
        questions = SurveyQuestion.objects.filter(survey=survey).order_by('order', 'id')
        questions_data = []
        for q in questions:
            questions_data.append({
                'id': q.id,
                'question_text': q.question_text,
                'question_type': q.question_type,
                'is_required': q.is_required,
                'options': q.options or [],
                'order': q.order,
            })

        survey_data = {
            'id': survey.id,
            'title': survey.title,
            'description': survey.description,
            'department': survey.department.name if survey.department else 'General',
            'anonymous_responses': survey.anonymous_responses,
            'questions': questions_data,
            'is_answered': is_answered,
        }

        # Add response info if answered
        if response_info:
            survey_data['answered_at'] = response_info['created_at'].isoformat()
            survey_data['your_rating'] = response_info['rating']
            survey_data['your_comment'] = response_info['comment'] or ''
            # Parse answers from comment if they're stored there
            your_answers = {}
            if response_info['comment']:
                lines = response_info['comment'].split('\n')
                for line in lines:
                    if line.startswith('• '):
                        # Format: "• Question text: Answer"
                        parts = line[2:].split(': ', 1)
                        if len(parts) == 2:
                            # Find the question ID by matching the question text
                            for q in questions_data:
                                if q['question_text'] == parts[0]:
                                    your_answers[str(q['id'])] = parts[1]
                                    break
            survey_data['your_answers'] = your_answers

        data.append(survey_data)

    return Response({'surveys': data})


@api_view(['POST'])
@permission_classes([AllowAny])
def submit_survey_response(request, survey_id):
    """Submit a survey response."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from ui.models import Survey, SurveyResponse, SurveyStatus, SurveyQuestion

    try:
        survey = Survey.objects.get(id=survey_id, status=SurveyStatus.ACTIVE)
    except Survey.DoesNotExist:
        return Response(
            {'error': 'Encuesta no encontrada'},
            status=status.HTTP_404_NOT_FOUND
        )

    # Check if already answered
    if SurveyResponse.objects.filter(survey=survey, patient=patient).exists():
        return Response(
            {'error': 'Ya has respondido esta encuesta'},
            status=status.HTTP_400_BAD_REQUEST
        )

    rating = request.data.get('rating')
    comment = request.data.get('comment', '')
    is_anonymous = request.data.get('is_anonymous', False)
    answers = request.data.get('answers', {})  # Dict of question_id -> answer

    # Calculate rating from answers if not provided directly
    if not rating and answers:
        # Try to calculate average from rating-type questions
        rating_values = []
        questions = SurveyQuestion.objects.filter(survey=survey)
        for q in questions:
            answer = answers.get(str(q.id))
            if q.question_type == 'rating' and answer:
                try:
                    rating_values.append(int(answer))
                except (ValueError, TypeError):
                    pass
        if rating_values:
            rating = round(sum(rating_values) / len(rating_values))

    # Default rating to 3 if still not set
    if not rating:
        rating = 3

    if not (1 <= int(rating) <= 5):
        return Response(
            {'error': 'La calificacion debe ser entre 1 y 5'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Create response with answers stored in a JSON field
    survey_response = SurveyResponse.objects.create(
        survey=survey,
        patient=patient,
        rating=int(rating),
        comment=comment,
        is_anonymous=is_anonymous,
    )

    # Store individual answers if the model supports it
    # For now, we can store them in the comment or as metadata
    if answers:
        # Format answers into the comment for record keeping
        questions = {str(q.id): q for q in SurveyQuestion.objects.filter(survey=survey)}
        answers_text = []
        for q_id, answer in answers.items():
            q = questions.get(q_id)
            if q:
                answers_text.append(f"• {q.question_text}: {answer}")
        if answers_text and not comment:
            survey_response.comment = "\n".join(answers_text)
            survey_response.save()

    # Response count is auto-calculated via property, no need to save

    return Response({
        'message': 'Encuesta enviada correctamente',
        'response_id': survey_response.id
    }, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([AllowAny])
def get_doctor_availability(request, doctor_id):
    """Check if a doctor has available slots on a specific date."""
    date_str = request.GET.get('date')

    if not date_str:
        return Response(
            {'error': 'Fecha requerida'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        doctor = MedicalStaff.objects.get(id=doctor_id, staff_type=StaffType.DOCTOR)
        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except (MedicalStaff.DoesNotExist, ValueError):
        return Response(
            {'error': 'Doctor o fecha invalidos'},
            status=status.HTTP_400_BAD_REQUEST
        )

    from ui.models import GeneralSettings
    settings = GeneralSettings.load()

    # Count existing appointments for this doctor on this date
    existing_count = Appointment.objects.filter(
        doctor=doctor,
        start_at__date=target_date,
        status__in=['PENDING', 'CONFIRMED']
    ).count()

    # Calculate max slots (30 min intervals)
    hours_available = settings.appointment_close_hour - settings.appointment_open_hour
    max_slots = hours_available * 2  # 2 slots per hour (30 min each)

    available_slots = max_slots - existing_count
    is_full = available_slots <= 0

    return Response({
        'doctor_id': doctor_id,
        'date': date_str,
        'is_full': is_full,
        'available_slots': max(0, available_slots),
        'total_slots': max_slots,
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def get_patient_notifications(request):
    """Get notifications for the patient."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    notifications = PatientNotification.objects.filter(patient=patient)[:50]

    unread_count = PatientNotification.objects.filter(
        patient=patient,
        is_read=False
    ).count()

    data = []
    for n in notifications:
        data.append({
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'type': n.notification_type,
            'is_read': n.is_read,
            'data': n.data,
            'created_at': n.created_at.isoformat(),
        })

    return Response({
        'notifications': data,
        'unread_count': unread_count,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def mark_notification_read(request, notification_id):
    """Mark a notification as read."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    try:
        notification = PatientNotification.objects.get(
            id=notification_id,
            patient=patient
        )
        notification.is_read = True
        notification.save()
        return Response({'message': 'Notificacion marcada como leida'})
    except PatientNotification.DoesNotExist:
        return Response(
            {'error': 'Notificacion no encontrada'},
            status=status.HTTP_404_NOT_FOUND
        )


@api_view(['POST'])
@permission_classes([AllowAny])
def mark_all_notifications_read(request):
    """Mark all notifications as read for the patient."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    PatientNotification.objects.filter(
        patient=patient,
        is_read=False
    ).update(is_read=True)

    return Response({'message': 'Todas las notificaciones marcadas como leidas'})


@api_view(['DELETE'])
@permission_classes([AllowAny])
def delete_notification(request, notification_id):
    """Delete a notification."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    try:
        notification = PatientNotification.objects.get(
            id=notification_id,
            patient=patient
        )
        notification.delete()
        return Response({'message': 'Notificacion eliminada'})
    except PatientNotification.DoesNotExist:
        return Response(
            {'error': 'Notificacion no encontrada'},
            status=status.HTTP_404_NOT_FOUND
        )


@api_view(['POST'])
@permission_classes([AllowAny])
def clear_all_notifications(request):
    """Elimina todas las notificaciones del paciente."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)
    PatientNotification.objects.filter(patient=patient).delete()
    return Response({'message': 'Notificaciones eliminadas'})


@api_view(['POST'])
@permission_classes([AllowAny])
def patient_request_queue_ticket(request):
    """Request a queue ticket for waiting room."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from reception.models import QueueTicket, AdmissionType, QueueStatus
    from departments.models import Department

    admission_type = request.data.get('admission_type', 'OUTPATIENT')
    department_id = request.data.get('department_id')

    # Validate admission type
    valid_types = [t[0] for t in AdmissionType.choices]
    if admission_type not in valid_types:
        admission_type = AdmissionType.OUTPATIENT

    # Get department (default to first outpatient department)
    if department_id:
        try:
            department = Department.objects.get(id=department_id, is_active=True)
        except Department.DoesNotExist:
            return Response(
                {'error': 'Departamento no encontrado'},
                status=status.HTTP_404_NOT_FOUND
            )
    else:
        department = Department.objects.filter(is_active=True).first()
        if not department:
            return Response(
                {'error': 'No hay departamentos disponibles'},
                status=status.HTTP_404_NOT_FOUND
            )

    # Check if patient already has an active ticket today
    from datetime import date
    today = date.today()
    existing_ticket = QueueTicket.objects.filter(
        patient=patient,
        ticket_date=today,
        status__in=[QueueStatus.WAITING, QueueStatus.CALLED]
    ).first()

    if existing_ticket:
        return Response({
            'message': 'Ya tienes un turno activo',
            'ticket': {
                'id': existing_ticket.id,
                'label': existing_ticket.ticket_label,
                'status': existing_ticket.status,
                'department': existing_ticket.department.name,
                'position': QueueTicket.objects.filter(
                    department=existing_ticket.department,
                    ticket_date=today,
                    status=QueueStatus.WAITING,
                    sequence_number__lt=existing_ticket.sequence_number
                ).count() + 1,
            }
        })

    # Create new ticket
    ticket = QueueTicket.objects.create(
        patient=patient,
        department=department,
        admission_type=admission_type,
    )

    # Count position in queue
    position = QueueTicket.objects.filter(
        department=department,
        ticket_date=today,
        status=QueueStatus.WAITING,
        sequence_number__lt=ticket.sequence_number
    ).count() + 1

    return Response({
        'message': 'Turno creado correctamente',
        'ticket': {
            'id': ticket.id,
            'label': ticket.ticket_label,
            'status': ticket.status,
            'department': department.name,
            'position': position,
        }
    }, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([AllowAny])
def patient_queue_status(request):
    """Get current queue status for the patient."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from ui.models import WaitingQueueTicket
    from django.db.models import Q
    from django.utils import timezone
    today = timezone.now().date()

    ACTIVE = ['WAITING', 'CALLING', 'ATTENDING', 'COMPLETED', 'DOCTOR_CALLING', 'IN_CONSULTATION']

    # Turno activo de hoy: por paciente O por la cedula del kiosco
    cond = Q(patient=patient)
    if patient.identity_document:
        cond |= Q(patient_cedula__iexact=patient.identity_document)
    ticket = (
        WaitingQueueTicket.objects
        .filter(cond, date=today, status__in=ACTIVE)
        .select_related('caja', 'assigned_room', 'assigned_doctor')
        .order_by('-arrived_at')
        .first()
    )

    if not ticket:
        # ¿Lo llamaron y no contesto? (NO_SHOW de los ultimos 30 min) -> avisar y luego desaparece
        from datetime import timedelta
        recent = timezone.now() - timedelta(minutes=30)
        missed = (
            WaitingQueueTicket.objects
            .filter(cond, date=today, status='NO_SHOW', completed_at__gte=recent)
            .order_by('-completed_at')
            .first()
        )
        if missed:
            return Response({
                'has_ticket': False,
                'missed': True,
                'missed_label': missed.ticket_number,
                'message': 'No contestaste el llamado, por lo que tu turno fue retirado de la fila.',
            })
        return Response({'has_ticket': False})

    # Posicion en la fila (solo si esta en espera)
    position = None
    if ticket.status == 'WAITING':
        base = WaitingQueueTicket.objects.filter(date=today, status='WAITING')
        if ticket.caja_id:
            base = base.filter(caja_id=ticket.caja_id)
        position = base.filter(arrived_at__lt=ticket.arrived_at).count() + 1

    caja_name = None
    if ticket.caja_id:
        caja_name = getattr(ticket.caja, 'name', None) or getattr(ticket.caja, 'code', None) or str(ticket.caja)

    # Datos del doctor (cuando el doctor llama / esta en consulta)
    with_doctor = ticket.status in ('DOCTOR_CALLING', 'IN_CONSULTATION')
    room_name = None
    if ticket.assigned_room_id:
        room_name = getattr(ticket.assigned_room, 'name', None) or str(ticket.assigned_room)
    doctor_name = None
    if ticket.assigned_doctor_id:
        d = ticket.assigned_doctor
        doctor_name = (getattr(getattr(d, 'user', None), 'get_full_name', lambda: '')() or
                       f"{getattr(d, 'first_name', '')} {getattr(d, 'last_name', '')}".strip() or str(d))

    # Cuando llama el doctor, el numero relevante es el del consultorio
    label = ticket.doctor_ticket_number if (with_doctor and ticket.doctor_ticket_number) else ticket.ticket_number

    return Response({
        'has_ticket': True,
        'ticket': {
            'id': ticket.id,
            'label': label,
            'reception_label': ticket.ticket_number,
            'doctor_label': ticket.doctor_ticket_number or None,
            'with_doctor': with_doctor,
            'status': ticket.status,
            'status_display': ticket.get_status_display(),
            'department': None,
            'desk': caja_name,
            'room': room_name,
            'doctor': doctor_name,
            'position': position,
            'created_at': ticket.arrived_at.isoformat() if ticket.arrived_at else None,
        }
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def patient_cancel_queue_ticket(request):
    """Cancela el turno activo del paciente."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)

    from ui.models import WaitingQueueTicket
    from django.db.models import Q
    from django.utils import timezone
    today = timezone.now().date()
    cond = Q(patient=patient)
    if patient.identity_document:
        cond |= Q(patient_cedula__iexact=patient.identity_document)
    ticket = WaitingQueueTicket.objects.filter(
        cond, date=today, status__in=['WAITING', 'CALLING']
    ).order_by('-arrived_at').first()
    if not ticket:
        return Response({'error': 'No tienes un turno activo'}, status=status.HTTP_404_NOT_FOUND)
    ticket.status = 'CANCELLED'
    ticket.completed_at = timezone.now()
    ticket.save(update_fields=['status', 'completed_at'])
    return Response({'success': True, 'message': 'Turno cancelado'})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_departments_for_queue(request):
    """Get active departments for queue selection."""
    from departments.models import Department

    departments = Department.objects.filter(is_active=True).order_by('name')

    return Response({
        'departments': [
            {'id': d.id, 'name': d.name, 'code': d.code}
            for d in departments
        ]
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def get_medical_history(request):
    """Get patient's medical history (attended appointments)."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from records.models import MedicalRecord

    records = (
        MedicalRecord.objects
        .filter(patient=patient)
        .select_related('doctor', 'doctor__user', 'doctor__job_position', 'appointment')
        .order_by('-created_at')
    )

    history = []
    for rec in records:
        doctor_name = None
        specialty = None
        doc = rec.doctor
        if doc:
            if doc.user and (doc.user.first_name or doc.user.last_name):
                doctor_name = f"{doc.user.first_name} {doc.user.last_name}".strip()
            else:
                doctor_name = f"{doc.first_name} {doc.last_name}".strip()
            specialty = doc.specialty or (doc.job_position.specialty if doc.job_position else None)

        when = rec.appointment.start_at if (rec.appointment and rec.appointment.start_at) else rec.created_at
        history.append({
            'id': rec.id,
            'date': when.date().isoformat(),
            'doctor_name': doctor_name or 'Medico',
            'specialty': specialty,
            'reason': rec.chief_complaint or (rec.appointment.reason if rec.appointment else ''),
            'symptoms': rec.symptoms or None,
            'physical_exam': rec.physical_exam or None,
            'diagnosis': rec.diagnosis or None,
            'treatment': rec.treatment or None,
            'notes': rec.clinical_notes or None,
            'status': rec.get_status_display(),
            'vitals': None,
        })

    # Cirugias del paciente
    surgeries = []
    try:
        from surgery.models import Surgery
        for s in Surgery.objects.filter(patient=patient).select_related('surgeon', 'surgeon__user').order_by('-scheduled_date'):
            sname = None
            if s.surgeon:
                if s.surgeon.user and (s.surgeon.user.first_name or s.surgeon.user.last_name):
                    sname = f"{s.surgeon.user.first_name} {s.surgeon.user.last_name}".strip()
                else:
                    sname = f"{s.surgeon.first_name} {s.surgeon.last_name}".strip()
            surgeries.append({
                'id': s.id,
                'date': s.scheduled_date.isoformat() if s.scheduled_date else None,
                'procedure': s.procedure_name,
                'diagnosis': s.diagnosis,
                'surgeon': sname,
                'status': s.get_status_display(),
                'preop_notes': s.preop_notes or None,
                'intraop_notes': s.intraop_notes or None,
                'postop_notes': s.postop_notes or None,
                'anesthesia_notes': s.anesthesia_notes or None,
                'complications': s.complications or None,
            })
    except Exception:
        pass

    # Notas clinicas (del doctor)
    clinical_notes = []
    try:
        from ui.models import DoctorNote
        for n in DoctorNote.objects.filter(patient=patient).select_related('doctor', 'doctor__user').order_by('-created_at')[:50]:
            nname = None
            if n.doctor:
                if n.doctor.user and (n.doctor.user.first_name or n.doctor.user.last_name):
                    nname = f"{n.doctor.user.first_name} {n.doctor.user.last_name}".strip()
                else:
                    nname = f"{n.doctor.first_name} {n.doctor.last_name}".strip()
            clinical_notes.append({
                'id': n.id,
                'date': n.created_at.date().isoformat(),
                'type': n.get_note_type_display(),
                'content': n.content,
                'doctor': nname,
            })
    except Exception:
        pass

    return Response({'history': history, 'surgeries': surgeries, 'clinical_notes': clinical_notes})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_doctors_to_rate(request):
    """Get doctors that have attended the patient and can be rated."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from appointments.models import Appointment, AppointmentStatus
    from django.db.models import Count, Avg

    # Get doctors who have attended this patient
    attended_appointments = Appointment.objects.filter(
        patient=patient,
        status=AppointmentStatus.ATTENDED
    ).values('doctor').annotate(
        appointments_count=Count('id')
    )

    doctor_ids = [a['doctor'] for a in attended_appointments]
    appointments_count_map = {a['doctor']: a['appointments_count'] for a in attended_appointments}

    if not doctor_ids:
        return Response({'doctors': []})

    doctors = MedicalStaff.objects.filter(
        id__in=doctor_ids
    ).select_related('user', 'job_position')

    # Get ratings given by this patient
    from ui.models import DoctorReview
    patient_reviews = DoctorReview.objects.filter(
        patient=patient,
        doctor_id__in=doctor_ids
    ).values('doctor_id', 'rating', 'comment')
    patient_reviews_map = {r['doctor_id']: r for r in patient_reviews}

    # Get average ratings for doctors
    avg_ratings = DoctorReview.objects.filter(
        doctor_id__in=doctor_ids
    ).values('doctor_id').annotate(avg=Avg('rating'))
    avg_ratings_map = {r['doctor_id']: r['avg'] for r in avg_ratings}

    result = []
    for doctor in doctors:
        review = patient_reviews_map.get(doctor.id)
        result.append({
            'id': doctor.id,
            'first_name': doctor.user.first_name if doctor.user else '',
            'last_name': doctor.user.last_name if doctor.user else '',
            'specialty': doctor.job_position.specialty if doctor.job_position else None,
            'appointments_count': appointments_count_map.get(doctor.id, 0),
            'my_rating': review['rating'] if review else None,
            'my_comment': review['comment'] if review else None,
            'avg_rating': avg_ratings_map.get(doctor.id),
        })

    return Response({'doctors': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_medical_orders(request):
    """Get patient's medical orders from consultations."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from appointments.models import ConsultationOrder

    orders = ConsultationOrder.objects.filter(
        patient=patient
    ).select_related('doctor__user').order_by('-created_at')

    result = []
    for order in orders:
        doctor_name = None
        if order.doctor and order.doctor.user:
            doctor_name = f"{order.doctor.user.first_name} {order.doctor.user.last_name}"

        result.append({
            'id': order.id,
            'order_type': order.order_type,
            'title': order.title,
            'description': order.description,
            'notes': order.notes,
            'referral_specialty': order.referral_specialty,
            'status': order.status,
            'status_display': order.get_status_display(),
            'valid_until': order.valid_until.isoformat() if order.valid_until else None,
            'doctor_name': doctor_name,
            'created_at': order.created_at.isoformat(),
        })

    return Response({'orders': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_patient_prescriptions(request):
    """Get patient's active prescriptions and medications."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from ui.models import Prescription, PrescriptionMedication
    from datetime import date
    from django.db.models import Q

    # Recetas pendientes (is_active=True) o ya reclamadas en farmacia (ticket DISPENSED).
    # Nota: al dispensar, la farmacia pone is_active=False, por eso hay que incluir esas.
    prescriptions = (
        Prescription.objects
        .filter(Q(is_active=True) | Q(pharmacy_tickets__status='DISPENSED'), patient=patient, hidden_in_app=False)
        .distinct()
        .select_related('doctor__user')
        .prefetch_related('medications', 'pharmacy_tickets')
        .order_by('-date')
    )

    result = []
    for rx in prescriptions:
        doctor_name = None
        if rx.doctor and rx.doctor.user:
            doctor_name = f"{rx.doctor.user.first_name} {rx.doctor.user.last_name}"

        # Reclamada/dispensada en farmacia
        dispensed = any(t.status == 'DISPENSED' for t in rx.pharmacy_tickets.all())
        # Vencida (paso su fecha de vencimiento)
        expired = bool(rx.expiration_date and date.today() > rx.expiration_date)
        claimable = (not dispensed) and (not expired)

        medications = []
        for med in rx.medications.all():
            # Calculate if the medication period has ended
            end_date = rx.date
            if med.duration_unit == 'DAYS':
                end_date = rx.date + timedelta(days=med.duration_value)
            elif med.duration_unit == 'WEEKS':
                end_date = rx.date + timedelta(weeks=med.duration_value)
            elif med.duration_unit == 'MONTHS':
                end_date = rx.date + timedelta(days=med.duration_value * 30)

            in_period = date.today() <= end_date
            # Solo "activo" si ya fue reclamado en farmacia Y dentro del periodo
            is_active = dispensed and in_period
            days_remaining = (end_date - date.today()).days if in_period else 0

            medications.append({
                'id': med.id,
                'name': med.name,
                'dosage': med.dosage,
                'route': med.route,
                'route_display': med.get_route_display(),
                'frequency': med.frequency,
                'frequency_display': med.get_frequency_display(),
                'duration_value': med.duration_value,
                'duration_unit': med.duration_unit,
                'special_instructions': med.special_instructions,
                'allow_refills': med.allow_refills,
                'refills_allowed': med.refills_allowed,
                'refills_used': med.refills_used,
                'refills_remaining': med.refills_remaining,
                'is_active': is_active,
                'claimed': dispensed,
                'claimable': claimable,
                'expired': expired,
                'days_remaining': days_remaining,
                'end_date': end_date.isoformat(),
            })

        result.append({
            'id': rx.id,
            'prescription_number': rx.prescription_number,
            'date': rx.date.isoformat(),
            'prescription_type': rx.prescription_type,
            'diagnosis': rx.diagnosis,
            'notes_for_pharmacist': rx.notes_for_pharmacist,
            'doctor_name': doctor_name,
            'medications': medications,
            'claimed': dispensed,
            'claimable': claimable,
            'expired': expired,
            'expiration_date': rx.expiration_date.isoformat() if rx.expiration_date else None,
            'refills_remaining': rx.refills_remaining,
        })

    # Get unclaimed prescriptions (those with refills remaining)
    unclaimed = [rx for rx in result if rx['refills_remaining'] > 0]

    return Response({
        'prescriptions': result,
        'unclaimed_count': len(unclaimed),
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def hide_prescription(request, prescription_id):
    """Oculta una receta de la app del paciente (no la borra del sistema)."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)
    from ui.models import Prescription
    from datetime import date
    try:
        rx = Prescription.objects.prefetch_related('pharmacy_tickets').get(id=prescription_id, patient=patient)
    except Prescription.DoesNotExist:
        return Response({'error': 'Receta no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    dispensed = any(t.status == 'DISPENSED' for t in rx.pharmacy_tickets.all())
    expired = bool(rx.expiration_date and date.today() > rx.expiration_date)
    if (not dispensed) and (not expired):
        return Response({'error': 'No puedes quitar una receta que aún no has reclamado.'}, status=status.HTTP_400_BAD_REQUEST)
    rx.hidden_in_app = True
    rx.save(update_fields=['hidden_in_app'])
    return Response({'success': True})


@api_view(['POST'])
@permission_classes([AllowAny])
def clear_prescriptions(request):
    """Oculta todas las recetas de la app del paciente."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response({'error': 'No autenticado'}, status=status.HTTP_401_UNAUTHORIZED)
    from ui.models import Prescription
    from datetime import date
    today = date.today()
    # Solo oculta las ya reclamadas o vencidas (no las pendientes por reclamar)
    ids = []
    for rx in Prescription.objects.filter(patient=patient, hidden_in_app=False).prefetch_related('pharmacy_tickets'):
        dispensed = any(t.status == 'DISPENSED' for t in rx.pharmacy_tickets.all())
        expired = bool(rx.expiration_date and today > rx.expiration_date)
        if dispensed or expired:
            ids.append(rx.id)
    Prescription.objects.filter(id__in=ids).update(hidden_in_app=True)
    return Response({'success': True, 'hidden': len(ids)})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_departments_list(request):
    """Get all departments for appointment selection."""
    from departments.models import Department

    departments = Department.objects.filter(is_active=True).order_by('name')

    result = []
    for dept in departments:
        result.append({
            'id': dept.id,
            'name': dept.name,
        })

    return Response({'departments': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_doctors_by_department(request):
    """Get available doctors filtered by department and optionally by date."""
    department_id = request.GET.get('department')
    date_str = request.GET.get('date')

    if not department_id:
        return Response(
            {'error': 'Departamento requerido'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Get doctors in this department
    doctors = MedicalStaff.objects.filter(
        staff_type=StaffType.DOCTOR,
        is_active=True,
        job_position__department_id=department_id
    ).select_related('user', 'job_position', 'job_position__department')

    selected_date = None
    if date_str:
        try:
            selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            selected_date = None

    result = []
    for doctor in doctors:
        # Solo doctores en turno ese dia (si se dio fecha)
        dias, h_ini, h_fin = _doctor_shift(doctor)
        if selected_date is not None and not _doctor_on_shift(doctor, selected_date):
            continue
        shift_txt = f"{h_ini.strftime('%H:%M')} - {h_fin.strftime('%H:%M')}" if (h_ini and h_fin) else None
        specialty_name = doctor.specialty if doctor.specialty else 'General'
        doctor_name = f"{doctor.first_name} {doctor.last_name}".strip()
        if doctor.user:
            doctor_name = f"{doctor.user.first_name} {doctor.user.last_name}".strip() or doctor_name

        # Calculate average rating
        avg_rating = DoctorReview.objects.filter(
            doctor=doctor,
            status='APPROVED'
        ).aggregate(avg=Avg('rating'))['avg']

        # Check availability for the given date
        is_available = True
        available_slots = None
        existing = 0
        if date_str:
            try:
                selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                # Check if there are existing appointments
                existing = Appointment.objects.filter(
                    doctor=doctor,
                    start_at__date=selected_date,
                    status__in=['PENDING', 'CONFIRMED']
                ).count()
                # Assuming max 8 appointments per day
                max_slots = 8
                is_available = existing < max_slots
                available_slots = max_slots - existing if is_available else 0
            except ValueError:
                pass

        first_name = doctor.user.first_name if doctor.user else doctor.first_name
        last_name = doctor.user.last_name if doctor.user else doctor.last_name
        result.append({
            'id': doctor.id,
            'first_name': first_name,
            'last_name': last_name,
            'nombre': first_name,
            'apellido': last_name,
            'name': doctor_name,
            'especialidad': specialty_name,
            'specialty': specialty_name,
            'photo': doctor.photo.url if doctor.photo else None,
            'rating': round(avg_rating, 1) if avg_rating else None,
            'is_available': is_available,
            'available_slots': available_slots,
            'shift': shift_txt,
            'shift_start': h_ini.strftime('%H:%M') if h_ini else None,
            'shift_end': h_fin.strftime('%H:%M') if h_fin else None,
        })

    return Response({'doctors': result})


@api_view(['GET'])
@permission_classes([AllowAny])
def get_nurses_to_rate(request):
    """Get nurses that have attended the patient and can be rated."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from django.db.models import Count, Avg
    from ui.models import NurseReview
    from patients.models import NursePatientAssignment

    # Enfermeras que han atendido al paciente (via asignaciones)
    assigns = (
        NursePatientAssignment.objects
        .filter(patient=patient)
        .values('nurse')
        .annotate(appointments_count=Count('id'))
    )
    nurse_user_ids = [a['nurse'] for a in assigns]
    count_by_user = {a['nurse']: a['appointments_count'] for a in assigns}

    if not nurse_user_ids:
        return Response({'nurses': []})

    nurses = MedicalStaff.objects.filter(
        user_id__in=nurse_user_ids
    ).select_related('user', 'job_position')
    nurse_ids = [n.id for n in nurses]
    # Mapa MedicalStaff.id -> conteo de asignaciones (via su user)
    appointments_count_map = {n.id: count_by_user.get(n.user_id, 0) for n in nurses}

    # Get ratings given by this patient
    patient_reviews = NurseReview.objects.filter(
        patient=patient,
        nurse_id__in=nurse_ids
    ).values('nurse_id', 'rating', 'comment')
    patient_reviews_map = {r['nurse_id']: r for r in patient_reviews}

    # Get average ratings for nurses
    avg_ratings = NurseReview.objects.filter(
        nurse_id__in=nurse_ids
    ).values('nurse_id').annotate(avg=Avg('rating'))
    avg_ratings_map = {r['nurse_id']: r['avg'] for r in avg_ratings}

    result = []
    for nurse in nurses:
        review = patient_reviews_map.get(nurse.id)
        first_name = nurse.user.first_name if nurse.user else nurse.first_name
        last_name = nurse.user.last_name if nurse.user else nurse.last_name
        result.append({
            'id': nurse.id,
            'first_name': first_name,
            'last_name': last_name,
            'role': nurse.job_position.title if nurse.job_position else 'Enfermera',
            'appointments_count': appointments_count_map.get(nurse.id, 0),
            'my_rating': review['rating'] if review else None,
            'my_comment': review['comment'] if review else None,
            'avg_rating': avg_ratings_map.get(nurse.id),
        })

    return Response({'nurses': result})


@api_view(['POST'])
@permission_classes([AllowAny])
def rate_nurse(request, nurse_id):
    """Rate a nurse."""
    patient = get_patient_from_token(request)
    if not patient:
        return Response(
            {'error': 'No autenticado'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    from ui.models import NurseReview

    try:
        nurse = MedicalStaff.objects.get(id=nurse_id)
    except MedicalStaff.DoesNotExist:
        return Response(
            {'error': 'Enfermera no encontrada'},
            status=status.HTTP_404_NOT_FOUND
        )

    rating = request.data.get('rating')
    comment = request.data.get('comment', '')

    if not rating or not (1 <= int(rating) <= 5):
        return Response(
            {'error': 'La calificacion debe ser entre 1 y 5'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Verify patient has been attended by this nurse (via asignacion)
    from patients.models import NursePatientAssignment
    has_assignment = NursePatientAssignment.objects.filter(
        patient=patient,
        nurse=nurse.user,
    ).exists()

    if not has_assignment:
        return Response(
            {'error': 'Solo puede calificar a enfermeras que lo han atendido'},
            status=status.HTTP_403_FORBIDDEN
        )

    review, created = NurseReview.objects.update_or_create(
        nurse=nurse,
        patient=patient,
        defaults={
            'rating': int(rating),
            'comment': comment,
            'is_verified_patient': True,
        }
    )

    return Response({
        'message': 'Calificacion enviada correctamente',
        'rating': review.rating
    })
