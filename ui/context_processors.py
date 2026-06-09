from django.db.models import Sum, F
from django.utils import timezone

from ui.models import GeneralSettings
from ui.utils import get_currency_symbol, format_currency, format_date


def hospital_settings(request):
    """Make hospital settings available in all templates."""
    try:
        settings = GeneralSettings.load()
        currency_symbol = get_currency_symbol(settings.currency) if settings else '$'
    except Exception:
        settings = None
        currency_symbol = '$'

    return {
        'hospital_settings': settings,
        'currency_symbol': currency_symbol,
    }


def dashboard_stats(request):
    """Provide dashboard statistics for admin templates."""
    # Only compute stats for admin pages to avoid overhead
    if not request.path.startswith('/admin/'):
        return {}

    from datetime import timedelta
    from patients.models import Patient
    from staff.models import MedicalStaff
    from appointments.models import Appointment
    from billing.models import Invoice

    today = timezone.now().date()
    first_day_this_month = today.replace(day=1)
    last_month_end = first_day_this_month - timedelta(days=1)
    first_day_last_month = last_month_end.replace(day=1)

    # Get counts with error handling
    try:
        patients_count = Patient.objects.count()
        # Patients added this month
        patients_this_month = Patient.objects.filter(
            created_at__gte=first_day_this_month
        ).count()
        # Patients added last month
        patients_last_month = Patient.objects.filter(
            created_at__gte=first_day_last_month,
            created_at__lt=first_day_this_month
        ).count()
    except Exception:
        patients_count = 0
        patients_this_month = 0
        patients_last_month = 0

    try:
        staff_count = MedicalStaff.objects.filter(is_active=True).count()
        # Staff added this month
        staff_this_month = MedicalStaff.objects.filter(
            is_active=True,
            created_at__gte=first_day_this_month
        ).count()
    except Exception:
        staff_count = 0
        staff_this_month = 0

    try:
        appointments_count = Appointment.objects.count()
        # Appointments this month
        appointments_this_month = Appointment.objects.filter(
            start_at__date__gte=first_day_this_month
        ).count()
        # Appointments last month
        appointments_last_month = Appointment.objects.filter(
            start_at__date__gte=first_day_last_month,
            start_at__date__lt=first_day_this_month
        ).count()
    except Exception:
        appointments_count = 0
        appointments_this_month = 0
        appointments_last_month = 0

    # Today's appointments
    try:
        today_appointments = Appointment.objects.filter(
            start_at__date=today
        ).count()
    except Exception:
        today_appointments = 0

    # Recent appointments for the list
    try:
        recent_appointments = Appointment.objects.select_related(
            'patient', 'doctor'
        ).order_by('-start_at')[:5]
    except Exception:
        recent_appointments = []

    # Total revenue calculations
    try:
        total_revenue_value = Invoice.objects.filter(
            status='PAID'
        ).aggregate(total=Sum('total'))['total'] or 0
        total_revenue = f"{total_revenue_value:,.2f}"

        # Revenue this month
        revenue_this_month = Invoice.objects.filter(
            status='PAID',
            created_at__gte=first_day_this_month
        ).aggregate(total=Sum('total'))['total'] or 0

        # Revenue last month
        revenue_last_month = Invoice.objects.filter(
            status='PAID',
            created_at__gte=first_day_last_month,
            created_at__lt=first_day_this_month
        ).aggregate(total=Sum('total'))['total'] or 0
    except Exception:
        total_revenue = "0.00"
        revenue_this_month = 0
        revenue_last_month = 0

    # Calculate percentage changes
    def calc_change(current, previous):
        if previous > 0:
            return round(((current - previous) / previous) * 100, 1)
        elif current > 0:
            return 100.0
        return None

    revenue_change = calc_change(revenue_this_month, revenue_last_month)
    appointments_change = calc_change(appointments_this_month, appointments_last_month)
    patients_change = calc_change(patients_this_month, patients_last_month)

    # Monthly chart data for the last 12 months
    import json
    from datetime import datetime
    from calendar import month_abbr
    from dateutil.relativedelta import relativedelta

    monthly_chart_data = []
    try:
        for i in range(11, -1, -1):
            month_date = today - relativedelta(months=i)
            month_start = datetime.combine(month_date.replace(day=1), datetime.min.time())
            if i > 0:
                next_month = month_date.replace(day=1) + relativedelta(months=1)
                month_end = datetime.combine(next_month, datetime.min.time())
            else:
                month_end = datetime.combine(today + timedelta(days=1), datetime.min.time())

            # Appointments for this month
            month_appointments = Appointment.objects.filter(
                start_at__gte=month_start,
                start_at__lt=month_end
            ).count()

            # New patients for this month
            month_patients = Patient.objects.filter(
                created_at__gte=month_start,
                created_at__lt=month_end
            ).count()

            monthly_chart_data.append({
                'month': month_abbr[month_date.month],
                'appointments': month_appointments,
                'patients': month_patients,
            })
    except Exception:
        # Fallback empty data
        monthly_chart_data = [{'month': month_abbr[i], 'appointments': 0, 'patients': 0} for i in range(1, 13)]

    # Calculate max values for scaling the chart
    max_appointments = max((d['appointments'] for d in monthly_chart_data), default=1) or 1
    max_patients = max((d['patients'] for d in monthly_chart_data), default=1) or 1

    # ============ ANALYTICS DATA ============
    from django.db.models import Count, Avg
    from departments.models import Department

    # Age distribution
    age_distribution = {'0-17': 0, '18-34': 0, '35-54': 0, '55-64': 0, '65+': 0}
    try:
        for patient in Patient.objects.all():
            age = patient.age
            if age is not None:
                if age < 18:
                    age_distribution['0-17'] += 1
                elif age < 35:
                    age_distribution['18-34'] += 1
                elif age < 55:
                    age_distribution['35-54'] += 1
                elif age < 65:
                    age_distribution['55-64'] += 1
                else:
                    age_distribution['65+'] += 1
    except Exception:
        pass

    age_total = sum(age_distribution.values()) or 1
    age_percentages = {k: round((v / age_total) * 100) for k, v in age_distribution.items()}

    # Convert to list for easier template rendering
    age_data = [
        {'range': '0-17', 'count': age_distribution['0-17'], 'percentage': age_percentages['0-17']},
        {'range': '18-34', 'count': age_distribution['18-34'], 'percentage': age_percentages['18-34']},
        {'range': '35-54', 'count': age_distribution['35-54'], 'percentage': age_percentages['35-54']},
        {'range': '55-64', 'count': age_distribution['55-64'], 'percentage': age_percentages['55-64']},
        {'range': '65+', 'count': age_distribution['65+'], 'percentage': age_percentages['65+']},
    ]

    # Revenue by department
    revenue_by_department = []
    try:
        dept_revenue = Invoice.objects.filter(status='PAID').values(
            'department__name'
        ).annotate(total=Sum('amount')).order_by('-total')[:5]

        max_dept_revenue = max((d['total'] for d in dept_revenue), default=1) or 1
        for dept in dept_revenue:
            if dept['department__name']:
                revenue_by_department.append({
                    'name': dept['department__name'],
                    'total': float(dept['total']),
                    'percentage': round((float(dept['total']) / float(max_dept_revenue)) * 100)
                })
    except Exception:
        pass

    # Patient satisfaction from surveys
    satisfaction_data = {
        'overall': 0,
        'wait_time': 0,
        'staff_friendliness': 0,
        'treatment': 0
    }
    try:
        from ui.models import Survey, SurveyResponse
        # Get average rating from all survey responses (scale 1-5, convert to percentage)
        avg_rating = SurveyResponse.objects.aggregate(avg=Avg('rating'))['avg']
        if avg_rating:
            satisfaction_data['overall'] = round((avg_rating / 5) * 100)
            satisfaction_data['staff_friendliness'] = satisfaction_data['overall']
            satisfaction_data['treatment'] = satisfaction_data['overall']
            satisfaction_data['wait_time'] = max(0, satisfaction_data['overall'] - 15)  # Slightly lower for wait times
    except Exception:
        pass

    # Staff performance (top staff by rating - only those with ratings > 0)
    top_staff = []
    try:
        staff_performance = MedicalStaff.objects.filter(
            is_active=True,
            rating__gt=0  # Only staff with actual ratings
        ).annotate(
            appointment_count=Count('appointments')
        ).order_by('-rating')[:5]

        for staff in staff_performance:
            top_staff.append({
                'name': f"Dr. {staff.first_name} {staff.last_name}",
                'role': staff.get_specialty_display() if hasattr(staff, 'get_specialty_display') else staff.specialty or 'Médico',
                'initials': f"{staff.first_name[0] if staff.first_name else ''}{staff.last_name[0] if staff.last_name else ''}".upper(),
                'appointments': staff.appointment_count,
                'rating': float(staff.rating),
            })
    except Exception:
        pass

    # Appointment types/reasons (group by common keywords)
    appointment_types = {'Consulta': 0, 'Control': 0, 'Seguimiento': 0, 'Emergencia': 0, 'Otro': 0}
    try:
        for apt in Appointment.objects.all():
            reason_lower = (apt.reason or '').lower()
            if 'consulta' in reason_lower:
                appointment_types['Consulta'] += 1
            elif 'control' in reason_lower:
                appointment_types['Control'] += 1
            elif 'seguimiento' in reason_lower:
                appointment_types['Seguimiento'] += 1
            elif 'emergencia' in reason_lower or 'urgencia' in reason_lower:
                appointment_types['Emergencia'] += 1
            else:
                appointment_types['Otro'] += 1
    except Exception:
        pass

    apt_total = sum(appointment_types.values()) or 1
    appointment_type_percentages = {k: round((v / apt_total) * 100) for k, v in appointment_types.items()}

    # Convert to list for easier template rendering
    appointment_type_data = [
        {'type': k, 'count': v, 'percentage': appointment_type_percentages[k]}
        for k, v in appointment_types.items()
    ]

    # ============ RECENT REPORT ACTIVITY ============
    from audit.models import ActivityLog
    from django.urls import reverse

    # Safe naturaltime function that works with USE_TZ=False
    def safe_naturaltime(dt):
        if dt is None:
            return ''
        # Use simple calculation since USE_TZ=False causes issues with naturaltime
        from datetime import datetime
        now = datetime.now()
        try:
            diff = now - dt
        except Exception:
            return ''
        if diff.days > 0:
            return f"hace {diff.days} dias"
        hours = diff.seconds // 3600
        if hours > 0:
            return f"hace {hours} horas"
        minutes = diff.seconds // 60
        if minutes > 0:
            return f"hace {minutes} min"
        return "ahora"

    recent_activity = []
    try:
        activity_logs = ActivityLog.objects.select_related('user').order_by('-created_at')[:5]
        for log in activity_logs:
            user_name = "Sistema"
            initials = "S"
            role_suffix = ""
            if log.user:
                if log.user.first_name or log.user.last_name:
                    user_name = f"{log.user.first_name} {log.user.last_name}".strip()
                else:
                    user_name = log.user.username
                initials = (
                    (log.user.first_name[0] if log.user.first_name else '') +
                    (log.user.last_name[0] if log.user.last_name else '')
                ).upper() or user_name[0].upper()
                # Add role suffix
                role_labels = {
                    'SUPERUSER': 'Superusuario',
                    'ADMIN': 'Admin',
                    'DOCTOR': 'Dr.',
                    'NURSE': 'Enf.',
                    'TECHNICIAN': 'Téc.',
                    'RECEPTION': 'Recep.',
                }
                if log.user.role in role_labels:
                    role_suffix = f" ({role_labels[log.user.role]})"

            # Translate action to Spanish
            action_translations = {
                'CREATE': 'creó',
                'UPDATE': 'actualizó',
                'DELETE': 'eliminó',
                'VIEW': 'vio',
                'LOGIN': 'inició sesión',
                'LOGOUT': 'cerró sesión',
                'create_patient': 'registró un paciente',
                'update_patient': 'actualizó un paciente',
                'delete_patient': 'eliminó un paciente',
                'create_appointment': 'creó una cita',
                'update_appointment': 'actualizó una cita',
                'cancel_appointment': 'canceló una cita',
                'reject_appointment': 'rechazó una cita',
                'approve_appointment': 'aprobó una cita',
                'reject_appointment_request': 'rechazó una solicitud de cita',
                'approve_appointment_request': 'aprobó una solicitud de cita',
                'create_appointment_request': 'creó una solicitud de cita',
                'create_charge': 'creó un cargo',
                'update_charge': 'actualizó un cargo',
                'delete_charge': 'eliminó un cargo',
                'create_invoice': 'creó una factura',
                'update_invoice': 'actualizó una factura',
                'create_insurer': 'creó una aseguradora',
                'update_insurer': 'actualizó una aseguradora',
                'create_prescription': 'creó una receta',
                'update_prescription': 'actualizó una receta',
                'create_lab_order': 'creó una orden de laboratorio',
                'create_surgery': 'programó una cirugía',
                'update_surgery': 'actualizó una cirugía',
                'create_admission': 'creó una admisión',
                'update_profile': 'actualizó su perfil',
            }
            action_key = log.action.lower()
            action_text = action_translations.get(action_key,
                action_translations.get(log.action.upper(),
                    log.action.replace('_', ' ').lower()))

            # Translate entity type to Spanish
            entity_translations = {
                'Patient': 'Paciente',
                'Appointment': 'Cita',
                'AppointmentRequest': 'Solicitud de cita',
                'Invoice': 'Factura',
                'Charge': 'Cargo',
                'Insurer': 'Aseguradora',
                'MedicalStaff': 'Personal Médico',
                'User': 'Usuario',
                'Department': 'Departamento',
                'Report': 'Reporte',
                'Prescription': 'Receta',
                'LabOrder': 'Orden de laboratorio',
                'Surgery': 'Cirugía',
            }
            entity_text = entity_translations.get(log.entity_type, log.entity_type)

            # Get entity name from details if available
            entity_name = ""
            if log.details:
                entity_name = log.details.get('name', log.details.get('title', ''))

            # Build view URL based on entity type
            view_url = None
            if log.entity_id:
                try:
                    if log.entity_type == 'Patient':
                        view_url = reverse('admin-pacientes-detalle', args=[log.entity_id])
                    elif log.entity_type == 'Appointment':
                        view_url = reverse('admin-citas')
                    elif log.entity_type == 'Invoice':
                        view_url = reverse('admin-billing-invoices')
                    elif log.entity_type == 'MedicalStaff':
                        view_url = reverse('admin-gestion')
                except Exception:
                    pass

            recent_activity.append({
                'user_name': user_name + role_suffix,
                'initials': initials,
                'action': action_text,
                'entity_type': entity_text,
                'entity_id': log.entity_id,
                'entity_name': entity_name,
                'view_url': view_url,
                'time': safe_naturaltime(log.created_at),
                'created_at': log.created_at,
            })
    except Exception:
        pass

    # ============ REAL NOTIFICATIONS ============
    from ui.models import InventoryItem
    notifications_unread = []
    notifications_today = []
    notifications_earlier = []

    try:
        from datetime import datetime, time as dt_time

        today_start = datetime.combine(today, dt_time.min)
        yesterday_start = today_start - timedelta(days=1)

        # Low inventory alerts (urgent)
        low_inventory = InventoryItem.objects.filter(
            quantity__lte=F('min_quantity'),
            quantity__gt=0
        ).select_related('category')[:3]
        for item in low_inventory:
            notifications_unread.append({
                'type': 'urgent',
                'icon': 'iconos/circle-alert.svg',
                'title': f'Stock bajo: {item.name}',
                'desc': f'Quedan {item.quantity} unidades. Mínimo requerido: {item.min_quantity}',
                'time': 'Urgente',
            })

        # Out of stock (urgent)
        out_of_stock = InventoryItem.objects.filter(quantity=0)[:2]
        for item in out_of_stock:
            notifications_unread.append({
                'type': 'urgent',
                'icon': 'iconos/circle-alert.svg',
                'title': f'Sin stock: {item.name}',
                'desc': 'El producto está agotado. Por favor reordene.',
                'time': 'Crítico',
            })

        # New appointment requests today
        new_appointments_today = Appointment.objects.filter(
            created_at__gte=today_start,
            status='PENDING'
        ).select_related('patient')[:3]
        for apt in new_appointments_today:
            notifications_unread.append({
                'type': 'info',
                'icon': 'iconos/calendar.svg',
                'title': 'Nueva solicitud de cita',
                'desc': f'{apt.patient.first_name} {apt.patient.last_name} solicitó cita para {apt.start_at.strftime("%d/%m")}',
                'time': safe_naturaltime(apt.created_at),
            })

        # New patients today
        new_patients = Patient.objects.filter(created_at__gte=today_start)[:2]
        for patient in new_patients:
            notifications_unread.append({
                'type': 'info',
                'icon': 'iconos/user-round.svg',
                'title': 'Nuevo registro de paciente',
                'desc': f'{patient.first_name} {patient.last_name} se ha registrado.',
                'time': safe_naturaltime(patient.created_at),
            })

        # Confirmed appointments today
        confirmed_today = Appointment.objects.filter(
            start_at__date=today,
            status='CONFIRMED'
        ).select_related('patient', 'doctor')[:3]
        for apt in confirmed_today:
            notifications_today.append({
                'type': 'success',
                'icon': 'iconos/circle-check.svg',
                'title': 'Cita confirmada',
                'desc': f'{apt.patient.first_name} con Dr. {apt.doctor.last_name} a las {apt.start_at.strftime("%H:%M")}',
                'time': safe_naturaltime(apt.created_at) if apt.created_at else 'Hoy',
            })

        # Paid invoices today
        paid_invoices = Invoice.objects.filter(
            status='PAID',
            updated_at__gte=today_start
        ).select_related('patient')[:2]
        for inv in paid_invoices:
            notifications_today.append({
                'type': 'success',
                'icon': 'iconos/dollar-sign.svg',
                'title': 'Factura pagada',
                'desc': f'{inv.patient.first_name} {inv.patient.last_name} pagó ${inv.total:,.2f}',
                'time': safe_naturaltime(inv.updated_at),
            })

        # Cancelled appointments (warning)
        cancelled = Appointment.objects.filter(
            status='CANCELLED',
            updated_at__gte=yesterday_start
        ).select_related('patient')[:2]
        for apt in cancelled:
            notifications_earlier.append({
                'type': 'warning',
                'icon': 'iconos/circle-alert.svg',
                'title': 'Cita cancelada',
                'desc': f'{apt.patient.first_name} {apt.patient.last_name} canceló su cita.',
                'time': safe_naturaltime(apt.updated_at),
            })

        # Staff changes from ActivityLog
        staff_activities = ActivityLog.objects.filter(
            entity_type='MedicalStaff',
            created_at__gte=yesterday_start
        ).select_related('user')[:2]
        for log in staff_activities:
            action = 'actualizó' if log.action == 'UPDATE' else 'registró'
            notifications_earlier.append({
                'type': 'info',
                'icon': 'iconos/users.svg',
                'title': 'Actualización de personal',
                'desc': f'Se {action} información del personal médico.',
                'time': safe_naturaltime(log.created_at),
            })

    except Exception:
        pass

    return {
        'today': today,
        'patients_count': f"{patients_count:,}",
        'staff_count': f"{staff_count:,}",
        'appointments_count': f"{appointments_count:,}",
        'today_appointments': today_appointments,
        'recent_appointments': recent_appointments,
        'total_revenue': total_revenue,
        # New patients this month
        'patients_this_month': patients_this_month,
        # New staff this month
        'staff_this_month': staff_this_month,
        # Appointments this month
        'appointments_this_month': appointments_this_month,
        # Percentage changes (None if no data to compare)
        'revenue_change': revenue_change,
        'appointments_change': appointments_change,
        'patients_change': patients_change,
        # Monthly chart data
        'monthly_chart_data': monthly_chart_data,
        'monthly_chart_json': json.dumps(monthly_chart_data),
        'chart_max_appointments': max_appointments,
        'chart_max_patients': max_patients,
        # Analytics data
        'age_distribution': age_distribution,
        'age_percentages': age_percentages,
        'age_data': age_data,
        'revenue_by_department': revenue_by_department,
        'satisfaction_data': satisfaction_data,
        'top_staff': top_staff,
        'appointment_types': appointment_types,
        'appointment_type_percentages': appointment_type_percentages,
        'appointment_type_data': appointment_type_data,
        # Recent activity
        'recent_activity': recent_activity,
        # Notifications
        'notifications_unread': notifications_unread,
        'notifications_today': notifications_today,
        'notifications_earlier': notifications_earlier,
        'notifications_unread_count': len(notifications_unread),
        'notifications_today_count': len(notifications_today),
        'notifications_earlier_count': len(notifications_earlier),
    }
