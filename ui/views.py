from functools import wraps

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Max, Q
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_POST
from django.utils import timezone


def nurse_required(view_func):
    """Decorator que requiere que el usuario tenga rol de enfermera."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        # Check if this is an API request
        is_api = (
            request.path.startswith('/api/') or
            request.headers.get('Accept', '').startswith('application/json') or
            request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        )

        if not request.user.is_authenticated:
            if is_api:
                return JsonResponse({'success': False, 'error': 'No autenticado'}, status=401)
            return redirect("/")

        from users.models import UserRole
        if not request.user.has_any_role(UserRole.NURSE, UserRole.HEAD_NURSE, UserRole.RECEPTION):
            if is_api:
                return JsonResponse({'success': False, 'error': 'Sin permiso para esta accion'}, status=403)
            messages.error(request, "No tienes permiso para acceder al portal de enfermería.")
            return redirect("/")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def doctor_required(view_func):
    """Decorator que requiere que el usuario tenga rol de doctor."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("/")
        from users.models import UserRole
        if not request.user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR):
            messages.error(request, "No tienes permiso para acceder al portal médico.")
            return redirect("/")
        return view_func(request, *args, **kwargs)
    return _wrapped_view

from appointments.models import AppointmentStatus
from departments.models import (
    Department,
    DepartmentRolePermission,
    DepartmentStaffAssignment,
    DepartmentStaffShift,
    DepartmentUnit,
    StaffShiftStatus,
)
from episodes.models import CareEpisode, EpisodeStatus
from patients.models import Patient
from reception.models import DeskAssignment, QueueStatus, QueueTicket, ServiceDesk


MODULE_DEFS = [
    {
        "key": "arrivals",
        "title": "Arribos",
        "description": "Llegadas asignadas al medico.",
        "url": "/staff/arrivals/",
        "roles_any": ["DOCTOR", "EMERGENCY_DOCTOR"],
    },
    {
        "key": "pharmacy",
        "title": "Farmacia",
        "description": "Validacion y entrega de ordenes medicas.",
        "url": "/staff/pharmacy/",
        "perm_any": ["PHARMACY_VALIDATE_ORDER"],
    },
    {
        "key": "records",
        "title": "Historia clinica",
        "description": "Registros medicos y diagnosticos.",
        "url": "/staff/records/",
        "perm_any": ["MEDICAL_RECORD_VIEW", "MEDICAL_RECORD_EDIT"],
    },
    {
        "key": "patients",
        "title": "Pacientes",
        "description": "Listado y estado clinico de pacientes.",
        "url": "/staff/patients/",
        "perm_any": ["MEDICAL_RECORD_VIEW"],
        "roles_any": ["RECEPTION", "ADMINISTRATIVE"],
    },
    {
        "key": "reception",
        "title": "Recepcion",
        "description": "Registro, admision y flujo inicial.",
        "url": "/staff/reception/",
        "roles_any": ["RECEPTION"],
    },
    {
        "key": "appointments",
        "title": "Citas",
        "description": "Agendar, confirmar y cancelar citas.",
        "url": "/staff/appointments/",
        "roles_any": ["RECEPTION"],
    },
    {
        "key": "occupancy",
        "title": "Ocupacion",
        "description": "Capacidad y ocupacion del departamento.",
        "url": "/staff/occupancy/",
        "perm_any": ["DEPARTMENT_VIEW_OCCUPANCY"],
    },
    {
        "key": "reports",
        "title": "Reportes",
        "description": "Resumenes de citas, pacientes y carga.",
        "url": "/staff/reports/",
        "roles_any": ["ADMINISTRATIVE"],
    },
    {
        "key": "shifts",
        "title": "Turnos",
        "description": "Gestion de turnos por unidad.",
        "url": "/staff/shifts/",
        "roles_any": ["ADMINISTRATIVE"],
    },
]


def build_staff_context(request):
    staff = getattr(request.user, "staff_profile", None)
    if not staff:
        return None
    assignment = (
        DepartmentStaffAssignment.objects.filter(staff=staff, is_active=True)
        .select_related("department")
        .first()
    )
    department = assignment.department if assignment else None
    role_code = request.user.role
    permissions = []
    if department:
        permissions = list(
            DepartmentRolePermission.objects.filter(
                department=department,
                role_code=role_code,
                is_allowed=True,
            ).values_list("permission_code", flat=True)
        )
    modules = []
    for module in MODULE_DEFS:
        perm_any = module.get("perm_any", [])
        roles_any = module.get("roles_any", [])
        allowed = False
        if perm_any and any(code in permissions for code in perm_any):
            allowed = True
        if roles_any and role_code in roles_any:
            allowed = True
        if allowed:
            modules.append(module)

    return {
        "staff": staff,
        "department": department,
        "role_code": role_code,
        "permissions": permissions,
        "modules": modules,
    }


def require_staff_access(request, perm_any=None, roles_any=None):
    if request.user.is_staff or request.user.is_superuser:
        return None, redirect("/admin/")
    context = build_staff_context(request)
    if not context:
        return None, HttpResponseForbidden("No tienes perfil de empleado activo.")
    permissions = context["permissions"]
    role_code = context["role_code"]
    if perm_any or roles_any:
        allowed = False
        if perm_any and any(code in permissions for code in perm_any):
            allowed = True
        if roles_any and role_code in roles_any:
            allowed = True
        if not allowed:
            return None, HttpResponseForbidden("No tienes permiso para este modulo.")
    return context, None


@login_required
def employee_onboarding(request):
    if not request.user.is_superuser and request.user.role != "ADMIN":
        return HttpResponseForbidden("Solo administradores pueden acceder a esta pantalla.")
    return render(request, "ui/employee_onboarding.html")


def staff_login(request):
    return redirect("public-dashboard")


@login_required(login_url="/")
def admin_management(request):
    """Gestión - Estructura organizacional del hospital"""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")
    modules = [
        {"title": "Departamentos", "url": "/admin/gestion/departments/", "desc": "Catalogo de departamentos del hospital."},
        {"title": "Unidades", "url": "/admin/gestion/units/", "desc": "Unidades por departamento."},
        {"title": "Especializaciones", "url": "/admin/gestion/specializations/", "desc": "Especialidades médicas."},
    ]
    return render(request, "admin/management/index.html", {"modules": modules})


@login_required(login_url="/")
def admin_gestion_departments(request):
    """Departments management page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from departments.models import Department
    from staff.models import MedicalStaff
    from django.db.models import Count

    departments = Department.objects.annotate(
        staff_count=Count('staff_assignments', distinct=True),
        services_count=Count('invoices', distinct=True)
    ).select_related('head_doctor__user').order_by('name')

    # Stats
    total_departments = departments.count()
    active_departments = departments.filter(is_active=True).count()
    total_staff = MedicalStaff.objects.filter(user__is_active=True).count()

    # Doctors for head of department dropdown
    doctors = MedicalStaff.objects.select_related('user').filter(
        user__is_active=True
    ).order_by('user__first_name', 'user__last_name')

    context = {
        'title': 'Departments',
        'departments': departments,
        'doctors': doctors,
        'stats': {
            'total_departments': total_departments,
            'active_departments': active_departments,
            'total_staff': total_staff,
        }
    }
    return render(request, "admin/gestion/departments.html", context)


@login_required(login_url="/")
def admin_gestion_specializations(request):
    """Specializations management page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from staff.models import Specialty, MedicalStaff, StaffType
    from django.db.models import Count, Subquery, OuterRef

    # Get all specializations
    specializations = list(Specialty.objects.order_by('name'))

    # Count doctors per specialty name
    for spec in specializations:
        spec.doctor_count = MedicalStaff.objects.filter(
            specialty=spec.name, is_active=True
        ).count()

    context = {
        'title': 'Especialidades',
        'specializations': specializations,
        'staff_types': StaffType.choices,
    }
    return render(request, "admin/gestion/specializations.html", context)


@login_required(login_url="/")
def admin_gestion_units(request):
    """Department units management page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from departments.models import DepartmentUnit, Department
    import json

    # Handle POST requests (create/update/delete)
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            action = data.get('action', 'create')

            if action == 'delete':
                unit_id = data.get('id')
                if unit_id:
                    DepartmentUnit.objects.filter(pk=unit_id).delete()
                    return JsonResponse({'success': True})
                return JsonResponse({'error': 'ID requerido'}, status=400)

            # Create or Update
            unit_id = data.get('id')
            name = data.get('name', '').strip()
            department_id = data.get('department')
            floor = data.get('floor', '').strip()
            section = data.get('section', '').strip()
            description = data.get('description', '').strip()
            is_active = data.get('is_active', True)

            if not name:
                return JsonResponse({'error': 'El nombre es requerido'}, status=400)
            if not department_id:
                return JsonResponse({'error': 'El departamento es requerido'}, status=400)

            try:
                department = Department.objects.get(pk=department_id)
            except Department.DoesNotExist:
                return JsonResponse({'error': 'Departamento no encontrado'}, status=400)

            if unit_id:
                # Update
                unit = DepartmentUnit.objects.get(pk=unit_id)
                unit.name = name
                unit.department = department
                unit.floor = floor
                unit.section = section
                unit.description = description
                unit.is_active = is_active
                unit.save()
            else:
                # Create
                unit = DepartmentUnit.objects.create(
                    name=name,
                    department=department,
                    floor=floor,
                    section=section,
                    description=description,
                    is_active=is_active
                )

            return JsonResponse({'success': True, 'id': unit.pk})
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    units = DepartmentUnit.objects.select_related('department').order_by('department__name', 'name')
    departments = Department.objects.filter(is_active=True).order_by('name')

    context = {
        'title': 'Unidades',
        'units': units,
        'departments': departments,
    }
    return render(request, "admin/gestion/units.html", context)


@login_required(login_url="/")
def admin_gestion_unit_form(request, pk=None):
    """Department unit create/edit form page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from departments.models import (
        DepartmentUnit, Department, DepartmentUnitType,
        UnitStatus, GenderRestriction, AgeRestriction, CareLevel
    )
    from staff.models import MedicalStaff

    unit = None
    error = None
    success = None

    if pk:
        try:
            unit = DepartmentUnit.objects.select_related('department', 'unit_head').get(pk=pk)
        except DepartmentUnit.DoesNotExist:
            return HttpResponseNotFound("Unidad no encontrada")

    if request.method == 'POST':
        try:
            name = request.POST.get('name', '').strip()
            unit_type = request.POST.get('unit_type', '')
            department_id = request.POST.get('department', '')
            status = request.POST.get('status', 'ACTIVE')
            floor = request.POST.get('floor', '').strip()
            section = request.POST.get('section', '').strip()
            description = request.POST.get('description', '').strip()
            max_capacity = int(request.POST.get('max_capacity', 0) or 0)
            current_occupancy = int(request.POST.get('current_occupancy', 0) or 0)
            unit_head_id = request.POST.get('unit_head', '') or None
            operates_24_hours = request.POST.get('operates_24_hours') == 'on'
            operates_weekends = request.POST.get('operates_weekends') == 'on'
            operating_hours_start = request.POST.get('operating_hours_start', '') or None
            operating_hours_end = request.POST.get('operating_hours_end', '') or None
            gender_restriction = request.POST.get('gender_restriction', 'NONE')
            age_restriction = request.POST.get('age_restriction', 'NONE')
            care_level = request.POST.get('care_level', 'LEVEL_1')
            phone_extension = request.POST.get('phone_extension', '').strip()
            email = request.POST.get('email', '').strip()
            special_requirements = request.POST.get('special_requirements', '').strip()
            notes = request.POST.get('notes', '').strip()

            if not name:
                raise ValueError("El nombre es requerido")
            if not unit_type:
                raise ValueError("El tipo de unidad es requerido")
            if not department_id:
                raise ValueError("El departamento es requerido")

            department = Department.objects.get(pk=department_id)

            if unit:
                # Update
                unit.name = name
                unit.unit_type = unit_type
                unit.department = department
                unit.status = status
                unit.floor = floor
                unit.section = section
                unit.description = description
                unit.max_capacity = max_capacity
                unit.current_occupancy = current_occupancy
                unit.unit_head_id = unit_head_id
                unit.operates_24_hours = operates_24_hours
                unit.operates_weekends = operates_weekends
                unit.operating_hours_start = operating_hours_start
                unit.operating_hours_end = operating_hours_end
                unit.gender_restriction = gender_restriction
                unit.age_restriction = age_restriction
                unit.care_level = care_level
                unit.phone_extension = phone_extension
                unit.email = email
                unit.special_requirements = special_requirements
                unit.notes = notes
                unit.is_active = status == 'ACTIVE'
                unit.save()
                success = "Unidad actualizada correctamente"
            else:
                # Create
                unit = DepartmentUnit.objects.create(
                    name=name,
                    unit_type=unit_type,
                    department=department,
                    status=status,
                    floor=floor,
                    section=section,
                    description=description,
                    max_capacity=max_capacity,
                    current_occupancy=current_occupancy,
                    unit_head_id=unit_head_id,
                    operates_24_hours=operates_24_hours,
                    operates_weekends=operates_weekends,
                    operating_hours_start=operating_hours_start,
                    operating_hours_end=operating_hours_end,
                    gender_restriction=gender_restriction,
                    age_restriction=age_restriction,
                    care_level=care_level,
                    phone_extension=phone_extension,
                    email=email,
                    special_requirements=special_requirements,
                    notes=notes,
                    is_active=status == 'ACTIVE'
                )
                return redirect('admin-gestion-units')

        except Department.DoesNotExist:
            error = "Departamento no encontrado"
        except ValueError as e:
            error = str(e)
        except Exception as e:
            error = str(e)

    departments = Department.objects.filter(is_active=True).order_by('name')
    staff_list = MedicalStaff.objects.select_related('user').filter(is_active=True).order_by('user__first_name')

    context = {
        'title': 'Editar Unidad' if unit else 'Nueva Unidad',
        'unit': unit,
        'departments': departments,
        'staff_list': staff_list,
        'unit_types': DepartmentUnitType.choices,
        'unit_statuses': UnitStatus.choices,
        'gender_restrictions': GenderRestriction.choices,
        'age_restrictions': AgeRestriction.choices,
        'care_levels': CareLevel.choices,
        'error': error,
        'success': success,
    }
    return render(request, "admin/gestion/unit_form.html", context)


@login_required(login_url="/")
def admin_gestion_unit_posts(request, pk):
    """Unit posts (puestos) management page for URPA, PREOP, etc."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from departments.models import DepartmentUnit, UnitPost, UnitPostStatus
    from staff.models import MedicalStaff, StaffType
    import json

    try:
        unit = DepartmentUnit.objects.select_related('department').get(pk=pk)
    except DepartmentUnit.DoesNotExist:
        return HttpResponseNotFound("Unidad no encontrada")

    error = None
    success = None

    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            action = data.get('action', 'create')

            if action == 'delete':
                post_id = data.get('id')
                if post_id:
                    UnitPost.objects.filter(pk=post_id, unit=unit).delete()
                    return JsonResponse({'success': True, 'message': 'Puesto eliminado'})

            elif action == 'update_status':
                post_id = data.get('id')
                new_status = data.get('status')
                if post_id and new_status:
                    post = UnitPost.objects.get(pk=post_id, unit=unit)
                    post.status = new_status
                    post.save()
                    return JsonResponse({'success': True, 'message': 'Estado actualizado'})

            elif action == 'assign_nurse':
                post_id = data.get('id')
                nurse_id = data.get('nurse_id')
                if post_id:
                    post = UnitPost.objects.get(pk=post_id, unit=unit)
                    if nurse_id:
                        nurse = MedicalStaff.objects.get(pk=nurse_id)
                        post.assigned_nurse = nurse
                    else:
                        post.assigned_nurse = None
                    post.save()
                    return JsonResponse({'success': True, 'message': 'Enfermera asignada'})

            else:
                # Create or update
                name = data.get('name', '').strip()
                status = data.get('status', 'AVAILABLE')
                has_monitor = data.get('has_monitor', True)
                has_oxygen = data.get('has_oxygen', True)
                has_suction = data.get('has_suction', True)
                has_iv_pump = data.get('has_iv_pump', False)
                has_ventilator = data.get('has_ventilator', False)
                is_active = data.get('is_active', True)
                nurse_id = data.get('assigned_nurse') or None
                custom_equipment = data.get('custom_equipment', '')

                post_id = data.get('id')

                # Validar límite de capacidad solo al crear (no al editar)
                if not post_id:
                    current_posts_count = UnitPost.objects.filter(unit=unit).count()
                    if unit.max_capacity and current_posts_count >= unit.max_capacity:
                        return JsonResponse({
                            'success': False,
                            'message': f'No se pueden crear más puestos. La unidad tiene capacidad máxima de {unit.max_capacity} puestos.'
                        }, status=400)

                if post_id:
                    post = UnitPost.objects.get(pk=post_id, unit=unit)
                    post.name = name
                    post.status = status
                    post.has_monitor = has_monitor
                    post.has_oxygen = has_oxygen
                    post.has_suction = has_suction
                    post.has_iv_pump = has_iv_pump
                    post.has_ventilator = has_ventilator
                    post.is_active = is_active
                    post.assigned_nurse_id = nurse_id
                    post.equipment_notes = custom_equipment
                    post.save()
                    return JsonResponse({'success': True, 'message': 'Puesto actualizado', 'id': post.pk})
                else:
                    # Generar código automático simple: P-01, P-02, etc.
                    existing_count = UnitPost.objects.filter(unit=unit).count()
                    new_code = f"P-{str(existing_count + 1).zfill(2)}"

                    post = UnitPost.objects.create(
                        unit=unit,
                        code=new_code,
                        name=name or f"Puesto {existing_count + 1}",
                        status=status,
                        has_monitor=has_monitor,
                        has_oxygen=has_oxygen,
                        has_suction=has_suction,
                        has_iv_pump=has_iv_pump,
                        has_ventilator=has_ventilator,
                        is_active=is_active,
                        assigned_nurse_id=nurse_id,
                        equipment_notes=custom_equipment
                    )
                    return JsonResponse({'success': True, 'message': 'Puesto creado', 'id': post.pk})

        except UnitPost.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'Puesto no encontrado'}, status=404)
        except MedicalStaff.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'Enfermera no encontrada'}, status=404)
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'message': 'Error en los datos'}, status=400)
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)

    # GET - Show posts list
    posts = UnitPost.objects.filter(unit=unit).select_related('assigned_nurse', 'assigned_nurse__user', 'assigned_nurse__job_position', 'current_patient').order_by('code')

    # Helper function to check if nurse is on shift (same logic as UnitPost model)
    def is_nurse_on_shift(nurse):
        from django.utils import timezone
        from departments.models import DepartmentStaffShift, StaffShiftStatus, OnCallAssignment
        if not nurse:
            return False
        now = timezone.now()

        # Check job position shift
        job = nurse.job_position
        if job and job.is_active and job.shift_start_time and job.shift_end_time:
            current_time = now.time()
            day_mapping = {0: 'MON', 1: 'TUE', 2: 'WED', 3: 'THU', 4: 'FRI', 5: 'SAT', 6: 'SUN'}
            day_code = day_mapping[now.weekday()]
            work_days = (job.work_days or '').upper()
            if not work_days or day_code in work_days:
                start = job.shift_start_time
                end = job.shift_end_time
                if start > end:
                    if current_time >= start or current_time <= end:
                        return True
                else:
                    if start <= current_time <= end:
                        return True

        # Check DepartmentStaffShift
        if DepartmentStaffShift.objects.filter(
            staff=nurse,
            department=unit.department,
            starts_at__lte=now,
            ends_at__gte=now,
            status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS]
        ).exists():
            return True

        # Check OnCallAssignment
        if OnCallAssignment.objects.filter(
            staff=nurse,
            on_call_room__department=unit.department,
            date=now.date(),
            is_active=True
        ).exists():
            return True

        return False

    # Add on_shift info to each post
    posts_with_shift = []
    for post in posts:
        post.nurse_on_shift = is_nurse_on_shift(post.assigned_nurse) if post.assigned_nurse else None
        posts_with_shift.append(post)

    # Filter nurses by department - only show nurses assigned to this unit's department
    # Exclude receptionists (by title or specialty)
    all_nurses = MedicalStaff.objects.filter(
        staff_type=StaffType.NURSE,
        is_active=True,
        job_position__department=unit.department
    ).exclude(
        job_position__title__icontains='recepcion'
    ).exclude(
        specialty__icontains='recepcion'
    ).select_related('user', 'job_position').order_by('user__first_name')

    # Add on_shift info to each nurse
    nurses = []
    for nurse in all_nurses:
        nurse.on_shift = is_nurse_on_shift(nurse)
        nurses.append(nurse)

    # Sort: nurses on shift first
    nurses.sort(key=lambda n: (not n.on_shift, n.user.first_name if n.user else ''))

    # Create notifications for patients without assigned nurse
    from ui.models import Notification, NotificationType
    from users.models import User
    patients_without_nurse = []
    for post in posts_with_shift:
        if post.current_patient and not post.assigned_nurse:
            patients_without_nurse.append({
                'patient': post.current_patient,
                'post': post
            })
            # Create notification for admin users (avoid duplicates)
            admin_users = User.objects.filter(is_staff=True, is_active=True)
            for admin in admin_users:
                notification_exists = Notification.objects.filter(
                    user=admin,
                    notification_type=NotificationType.ALERT,
                    link=f'/admin/gestion/units/{unit.pk}/puestos/',
                    is_read=False,
                    title__contains=post.current_patient.first_name
                ).exists()
                if not notification_exists:
                    Notification.create_notification(
                        user=admin,
                        title=f'Paciente sin enfermera en {unit.name}',
                        message=f'{post.current_patient.first_name} {post.current_patient.last_name} en {post.name} no tiene enfermera asignada.',
                        notification_type=NotificationType.ALERT,
                        icon='exclamation-triangle',
                        link=f'/admin/gestion/units/{unit.pk}/puestos/'
                    )

    context = {
        'title': f'Puestos - {unit.name}',
        'unit': unit,
        'posts': posts_with_shift,
        'nurses': nurses,
        'post_statuses': UnitPostStatus.choices,
        'error': error,
        'success': success,
        'patients_without_nurse': patients_without_nurse,
    }
    return render(request, "admin/gestion/unit_posts.html", context)


@login_required(login_url="/")
def admin_gestion_post_clinical(request, post_pk):
    """Clinical information page for a patient in a unit post."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from departments.models import UnitPost
    from records.models import VitalSigns
    from patients.models import NursingNote
    from ui.models import Prescription

    try:
        post = UnitPost.objects.select_related(
            'unit', 'unit__department', 'current_patient', 'current_surgery', 'assigned_nurse', 'assigned_nurse__user'
        ).get(pk=post_pk)
    except UnitPost.DoesNotExist:
        return HttpResponseNotFound("Puesto no encontrado")

    if not post.current_patient:
        return HttpResponseNotFound("No hay paciente asignado a este puesto")

    patient = post.current_patient
    surgery = post.current_surgery

    # Determine the start time for filtering clinical data
    # Use surgery's actual_start if available, otherwise use last 24 hours
    from django.utils import timezone
    from datetime import timedelta

    if surgery and surgery.actual_start:
        filter_start = surgery.actual_start
    else:
        filter_start = timezone.now() - timedelta(hours=24)

    # Get vital signs recorded during this stay
    vitals = VitalSigns.objects.filter(
        patient=patient,
        recorded_at__gte=filter_start
    ).order_by('-recorded_at')[:20]

    # Get nursing notes recorded during this stay
    notes = NursingNote.objects.filter(
        patient=patient,
        created_at__gte=filter_start
    ).order_by('-created_at')[:20]

    # Get prescriptions created during this stay (not old prescriptions from consultations)
    prescriptions = Prescription.objects.filter(
        patient=patient,
        is_active=True,
        created_at__gte=filter_start
    ).prefetch_related('medications').order_by('-created_at')[:10]

    context = {
        'title': f'Info Clínica - {patient.first_name} {patient.last_name}',
        'post': post,
        'unit': post.unit,
        'patient': patient,
        'surgery': surgery,
        'vitals': vitals,
        'notes': notes,
        'prescriptions': prescriptions,
        'filter_start': filter_start,
    }
    return render(request, "admin/gestion/post_clinical.html", context)


@login_required(login_url="/")
def admin_gestion_unit_detail(request, pk):
    """Unit detail page (read-only view)."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from departments.models import DepartmentUnit, UnitPost

    try:
        unit = DepartmentUnit.objects.select_related('department', 'unit_head', 'unit_head__user').get(pk=pk)
    except DepartmentUnit.DoesNotExist:
        return HttpResponseNotFound("Unidad no encontrada")

    # Get posts statistics
    posts = UnitPost.objects.filter(unit=unit)
    posts_count = posts.count()
    available_count = posts.filter(status='AVAILABLE').count()
    occupied_count = posts.filter(status='OCCUPIED').count()

    context = {
        'title': f'Detalles - {unit.name}',
        'unit': unit,
        'posts_count': posts_count,
        'available_count': available_count,
        'occupied_count': occupied_count,
    }
    return render(request, "admin/gestion/unit_detail.html", context)


@login_required(login_url="/")
def admin_on_call_rooms(request):
    """On-call rooms management page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from departments.models import (
        OnCallRoom, OnCallRoomStatus, OnCallAssignment, OnCallShiftType,
        Department, DepartmentStaffShift, StaffShiftStatus, DepartmentRoom
    )
    from staff.models import MedicalStaff, StaffType
    from ui.models import Notification, NotificationType
    from users.models import User
    import json

    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            action = data.get('action', 'create')

            if action == 'delete':
                room_id = data.get('id')
                if room_id:
                    OnCallRoom.objects.filter(pk=room_id).delete()
                    return JsonResponse({'success': True})
                return JsonResponse({'error': 'ID requerido'}, status=400)

            if action == 'assign_staff':
                room_id = data.get('room_id')
                staff_ids = data.get('staff_ids', [])
                if not room_id:
                    return JsonResponse({'error': 'Sala requerida'}, status=400)

                room = OnCallRoom.objects.get(pk=room_id)
                today = timezone.now().date()

                # Remove existing assignments for today
                OnCallAssignment.objects.filter(on_call_room=room, date=today).delete()

                # Create new assignments
                for staff_id in staff_ids:
                    staff = MedicalStaff.objects.select_related('job_position').get(pk=staff_id)
                    # Get shift times from JobPosition
                    job = staff.job_position
                    if job:
                        start_time = job.shift_start_time or timezone.now().time().replace(hour=0, minute=0)
                        end_time = job.shift_end_time or timezone.now().time().replace(hour=23, minute=59)
                        OnCallAssignment.objects.create(
                            on_call_room=room,
                            staff=staff,
                            date=today,
                            start_time=start_time,
                            end_time=end_time,
                            created_by=request.user
                        )

                return JsonResponse({'success': True})

            room_id = data.get('id')
            name = data.get('name', '').strip()
            department_id = data.get('department')
            location = data.get('location', '').strip()
            floor = data.get('floor', '').strip()
            capacity = data.get('capacity', 5)
            phone_extension = data.get('phone_extension', '').strip()
            status = data.get('status', 'ACTIVE')
            description = data.get('description', '').strip()
            is_active = data.get('is_active', True)
            # Staff type configuration
            is_mixed = data.get('is_mixed', True)
            allows_doctors = data.get('allows_doctors', True)
            allows_nurses = data.get('allows_nurses', True)
            allows_technicians = data.get('allows_technicians', False)
            min_doctors = data.get('min_doctors', 0)
            min_nurses = data.get('min_nurses', 0)

            if not name:
                return JsonResponse({'error': 'Nombre requerido'}, status=400)
            if not department_id:
                return JsonResponse({'error': 'Departamento requerido'}, status=400)

            department = Department.objects.get(pk=department_id)

            if room_id:
                room = OnCallRoom.objects.get(pk=room_id)
                room.name = name
                room.department = department
                room.location = location
                room.floor = floor
                room.capacity = capacity
                room.phone_extension = phone_extension
                room.status = status
                room.description = description
                room.is_active = is_active
                room.is_mixed = is_mixed
                room.allows_doctors = allows_doctors
                room.allows_nurses = allows_nurses
                room.allows_technicians = allows_technicians
                room.min_doctors = min_doctors
                room.min_nurses = min_nurses
                room.save()
            else:
                code = OnCallRoom.generate_next_code()
                room = OnCallRoom.objects.create(
                    name=name,
                    code=code,
                    department=department,
                    location=location,
                    floor=floor,
                    capacity=capacity,
                    phone_extension=phone_extension,
                    status=status,
                    description=description,
                    is_active=is_active,
                    is_mixed=is_mixed,
                    allows_doctors=allows_doctors,
                    allows_nurses=allows_nurses,
                    allows_technicians=allows_technicians,
                    min_doctors=min_doctors,
                    min_nurses=min_nurses
                )

            return JsonResponse({'success': True, 'id': room.pk, 'code': room.code})
        except json.JSONDecodeError:
            return JsonResponse({'error': 'JSON inválido'}, status=400)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    rooms = OnCallRoom.objects.select_related('department').order_by('department__name', 'name')
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get current datetime for shift calculation
    now = timezone.now()
    current_time = now.time()
    # Day mapping for work_days field
    day_mapping = {0: 'MON', 1: 'TUE', 2: 'WED', 3: 'THU', 4: 'FRI', 5: 'SAT', 6: 'SUN'}
    current_day_code = day_mapping[now.weekday()]

    # Build auto-assigned staff data for each room
    rooms_with_staff = []
    overcapacity_rooms = []

    # Helper function to check if staff is currently on shift
    def is_on_shift(job, current_time, current_day_code):
        if not job or not job.shift_start_time or not job.shift_end_time:
            return False  # No shift assigned

        # Check if current day is in work_days (empty means no days assigned)
        work_days = job.work_days.upper() if job.work_days else ''
        if not work_days or current_day_code not in work_days:
            return False

        # Check if current time is within shift hours
        start = job.shift_start_time
        end = job.shift_end_time

        # Handle overnight shifts (e.g., 22:00 - 06:00)
        if start > end:
            return current_time >= start or current_time <= end
        else:
            return start <= current_time <= end

    # Get IDs of staff with assigned consultation rooms (they can't be in on-call rooms)
    from staff.models import JobPosition
    staff_with_assigned_rooms = set(
        DepartmentRoom.objects.filter(
            assigned_doctor__isnull=False,
            is_active=True
        ).values_list('assigned_doctor_id', flat=True)
    )

    # Get all active staff with job_positions that have shifts assigned
    all_staff_with_shifts = MedicalStaff.objects.filter(
        is_active=True,
        job_position__isnull=False,
        job_position__is_active=True,
        job_position__shift_start_time__isnull=False,
        job_position__shift_end_time__isnull=False,
    ).exclude(
        job_position__work_days=''  # Exclude staff without work days assigned
    ).exclude(
        job_position__work_days__isnull=True
    ).exclude(
        pk__in=staff_with_assigned_rooms  # Exclude staff with assigned consultation rooms
    ).select_related('user', 'job_position', 'job_position__department')

    # Build staff by department (ALL staff with shifts, marking availability)
    all_staff_by_dept = {}
    on_shift_staff_by_dept = {}

    for staff in all_staff_with_shifts:
        job = staff.job_position
        if not job:
            continue

        dept_id = job.department_id
        if dept_id not in all_staff_by_dept:
            all_staff_by_dept[dept_id] = []
            on_shift_staff_by_dept[dept_id] = []

        staff_name = staff.user.get_full_name() if staff.user else f"{staff.first_name} {staff.last_name}"
        shift_start = job.shift_start_time.strftime('%H:%M') if job.shift_start_time else '00:00'
        shift_end = job.shift_end_time.strftime('%H:%M') if job.shift_end_time else '23:59'
        currently_on_shift = is_on_shift(job, current_time, current_day_code)

        # Parse work_days to readable names
        day_names = {"MON": "L", "TUE": "M", "WED": "X", "THU": "J", "FRI": "V", "SAT": "S", "SUN": "D"}
        work_days_str = job.work_days or ''
        work_days_display = ', '.join([day_names.get(d.strip().upper(), d) for d in work_days_str.split(',') if d.strip()])

        staff_info = {
            'id': staff.id,
            'name': staff_name,
            'type': staff.staff_type,
            'shift_start': shift_start,
            'shift_end': shift_end,
            'is_available': currently_on_shift,
            'work_days': work_days_display,
        }

        all_staff_by_dept[dept_id].append(staff_info)
        if currently_on_shift:
            on_shift_staff_by_dept[dept_id].append(staff_info)

    # Helper to filter staff by room's allowed types
    def filter_staff_by_room_rules(staff_list, room):
        if room.is_mixed:
            return staff_list  # Mixed room allows all types

        allowed_types = set()
        if room.allows_doctors:
            allowed_types.add(StaffType.DOCTOR)
        if room.allows_nurses:
            allowed_types.add(StaffType.NURSE)
        if room.allows_technicians:
            allowed_types.add(StaffType.TECHNICIAN)

        return [s for s in staff_list if s['type'] in allowed_types]

    today = now.date()

    # Helper to get staff type label
    def get_staff_type_label(staff_type):
        labels = {
            StaffType.DOCTOR: "Médico",
            StaffType.NURSE: "Enfermera",
            StaffType.TECHNICIAN: "Técnico",
            StaffType.ADMIN: "Admin",
        }
        return labels.get(staff_type, staff_type)

    for room in rooms:
        # First check for manual assignments for today
        manual_assignments = OnCallAssignment.objects.filter(
            on_call_room=room,
            date=today,
            is_active=True
        ).select_related('staff', 'staff__user', 'staff__job_position')

        assigned_staff = []
        assigned_staff_ids = set()

        # Add manually assigned staff
        for assignment in manual_assignments:
            staff = assignment.staff
            staff_name = staff.user.get_full_name() if staff.user else f"{staff.first_name} {staff.last_name}"
            # Check if this staff is currently on shift
            currently_on_shift = is_on_shift(staff.job_position, current_time, current_day_code) if staff.job_position else False
            # Parse work_days
            day_names = {"MON": "L", "TUE": "M", "WED": "X", "THU": "J", "FRI": "V", "SAT": "S", "SUN": "D"}
            work_days_str = staff.job_position.work_days if staff.job_position and staff.job_position.work_days else ''
            work_days_display = ', '.join([day_names.get(d.strip().upper(), d) for d in work_days_str.split(',') if d.strip()])
            assigned_staff.append({
                'id': staff.id,
                'name': staff_name,
                'type': staff.staff_type,
                'type_label': get_staff_type_label(staff.staff_type),
                'shift_start': assignment.start_time.strftime('%H:%M'),
                'shift_end': assignment.end_time.strftime('%H:%M'),
                'is_manual': True,
                'is_available': currently_on_shift,
                'work_days': work_days_display,
            })
            assigned_staff_ids.add(staff.id)

        # If no manual assignments, show ALL staff with shifts for this department
        if not manual_assignments.exists():
            # Use all staff with shifts for this department, filtered by room rules
            dept_staff = all_staff_by_dept.get(room.department_id, [])
            filtered_staff = filter_staff_by_room_rules(dept_staff, room)
            for staff_info in filtered_staff:
                assigned_staff.append({
                    'id': staff_info['id'],
                    'name': staff_info['name'],
                    'type': staff_info['type'],
                    'type_label': get_staff_type_label(staff_info['type']),
                    'shift_start': staff_info['shift_start'],
                    'shift_end': staff_info['shift_end'],
                    'is_manual': False,
                    'is_available': staff_info['is_available'],
                    'work_days': staff_info.get('work_days', ''),
                })
                assigned_staff_ids.add(staff_info['id'])

        # Count only staff currently on shift for capacity
        on_shift_count = sum(1 for s in assigned_staff if s.get('is_available', True))
        is_over_capacity = on_shift_count > room.capacity

        # Get available staff for assignment modal (filtered by room rules)
        dept_all_staff = all_staff_by_dept.get(room.department_id, [])
        available_for_assignment = filter_staff_by_room_rules(dept_all_staff, room)

        rooms_with_staff.append({
            'room': room,
            'auto_staff': assigned_staff,
            'assigned_staff_ids': list(assigned_staff_ids),
            'current_count': on_shift_count,
            'total_assigned': len(assigned_staff),
            'is_over_capacity': is_over_capacity,
            'overflow_count': on_shift_count - room.capacity if is_over_capacity else 0,
            'available_staff': available_for_assignment,
        })

        # Track overcapacity for notifications
        if is_over_capacity:
            overcapacity_rooms.append({
                'room': room,
                'current': on_shift_count,
                'capacity': room.capacity,
                'overflow': on_shift_count - room.capacity
            })

    # Create notifications for admin users about overcapacity
    if overcapacity_rooms:
        admin_users = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True))
        for room_info in overcapacity_rooms:
            room = room_info['room']
            # Check if notification already exists today for this room
            today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            existing = Notification.objects.filter(
                notification_type=NotificationType.ON_CALL_ROOM,
                link=f"/admin/gestion/on-call-rooms/",
                created_at__gte=today_start,
                title__icontains=room.code
            ).exists()

            if not existing:
                for admin in admin_users:
                    Notification.create_notification(
                        user=admin,
                        title=f"⚠️ Capacidad excedida: {room.code}",
                        message=f"La sala de guardia '{room.name}' ({room.department.name}) tiene {room_info['current']} personas asignadas pero su capacidad es de {room_info['capacity']}. Exceso: {room_info['overflow']} personas.",
                        notification_type=NotificationType.ON_CALL_ROOM,
                        icon="alert-triangle",
                        link="/admin/gestion/on-call-rooms/"
                    )

    context = {
        'title': 'Salas de Guardia',
        'rooms': rooms,
        'rooms_with_staff': rooms_with_staff,
        'departments': departments,
        'statuses': OnCallRoomStatus.choices,
        'overcapacity_count': len(overcapacity_rooms),
    }
    return render(request, "admin/gestion/on_call_rooms.html", context)


@login_required(login_url="/")
def staff_home(request):
    context, response = require_staff_access(request)
    if response:
        return response
    return render(request, "ui/staff_home.html", context)


@login_required(login_url="/")
def staff_arrivals(request):
    context, response = require_staff_access(request, roles_any=["DOCTOR", "EMERGENCY_DOCTOR"])
    if response:
        return response
    return render(request, "ui/staff_module_arrivals.html", context)


@login_required(login_url="/")
def staff_pharmacy(request):
    context, response = require_staff_access(request, perm_any=["PHARMACY_VALIDATE_ORDER"])
    if response:
        return response
    return render(request, "ui/staff_module_pharmacy.html", context)


@login_required(login_url="/")
def staff_records(request):
    context, response = require_staff_access(request, perm_any=["MEDICAL_RECORD_VIEW", "MEDICAL_RECORD_EDIT"])
    if response:
        return response
    return render(request, "ui/staff_module_records.html", context)


@login_required(login_url="/")
def staff_appointments(request):
    context, response = require_staff_access(request, roles_any=["RECEPTION"])
    if response:
        return response
    return render(request, "ui/staff_module_appointments.html", context)


@login_required(login_url="/")
def staff_occupancy(request):
    context, response = require_staff_access(request, perm_any=["DEPARTMENT_VIEW_OCCUPANCY"])
    if response:
        return response
    return render(request, "ui/staff_module_occupancy.html", context)


@login_required(login_url="/")
def staff_patients(request):
    context, response = require_staff_access(
        request,
        perm_any=["MEDICAL_RECORD_VIEW"],
        roles_any=["RECEPTION", "ADMINISTRATIVE"],
    )
    if response:
        return response
    return render(request, "ui/staff_module_patients.html", context)


@login_required(login_url="/")
def staff_reports(request):
    context, response = require_staff_access(request, roles_any=["ADMINISTRATIVE"])
    if response:
        return response
    return render(request, "ui/staff_module_reports.html", context)


@login_required(login_url="/")
def staff_shifts(request):
    context, response = require_staff_access(request, roles_any=["ADMINISTRATIVE"])
    if response:
        return response
    return render(request, "ui/staff_module_shifts.html", context)


@login_required(login_url="/")
def staff_reception(request):
    context, response = require_staff_access(request, roles_any=["RECEPTION"])
    if response:
        return response
    return render(request, "ui/staff_module_reception.html", context)


@login_required(login_url="/staff/login/")
def staff_logout(request):
    logout(request)
    return redirect("public-dashboard")


def tv_screen(request):
    departments = Department.objects.filter(is_active=True).order_by("name")
    return render(request, "ui/staff_tv.html", {"departments": departments})


@ensure_csrf_cookie
def kiosk_screen(request):
    """Ticket machine / kiosk for patients to get queue numbers."""
    from ui.models import GeneralSettings, Caja, CajaAssignment, WaitingQueueTicket
    from django.utils import timezone

    today = timezone.now().date()
    hospital_settings = GeneralSettings.load()

    # Count waiting tickets
    waiting_count = WaitingQueueTicket.objects.filter(
        date=today,
        status__in=['WAITING', 'CALLING']
    ).count()

    # Count open cajas (with active assignments)
    cajas_open = CajaAssignment.objects.filter(
        date=today,
        is_active=True
    ).count()

    # Check if service is available (at least one caja with staff assigned)
    service_available = cajas_open > 0

    # Estimate wait time (5 min per person, divided by open cajas)
    if cajas_open > 0:
        wait_minutes = (waiting_count * 5) // cajas_open
    else:
        wait_minutes = 0

    context = {
        'hospital_settings': hospital_settings,
        'hospital_name': hospital_settings.hospital_name if hospital_settings else 'MediCore Hospital',
        'waiting_count': waiting_count,
        'cajas_open': cajas_open,
        'wait_time': wait_minutes,
        'service_available': service_available,
    }
    return render(request, "kiosk/ticket_machine.html", context)


def caja_tv_display(request):
    """TV display selector - shows configured screens to choose from."""
    from ui.models import GeneralSettings, PantallaTurnos

    hospital_settings = GeneralSettings.load()
    pantallas = PantallaTurnos.objects.filter(is_active=True).order_by('orden', 'nombre')

    context = {
        'hospital_settings': hospital_settings,
        'hospital_name': hospital_settings.hospital_name if hospital_settings else 'MediCore Hospital',
        'pantallas': pantallas,
    }
    return render(request, "kiosk/tv_selector.html", context)


def doctor_tv_display(request):
    """TV display selector - redirects to main selector."""
    return redirect("pantalla-turnos")


def pantalla_turnos_config(request, pantalla_id):
    """TV display using configured screen from admin.

    Usage:
    - /pantalla/1/ - Shows screen with ID 1 as configured in admin
    """
    import json
    from ui.models import GeneralSettings, PantallaTurnos, TipoPantalla
    from django.shortcuts import get_object_or_404

    pantalla = get_object_or_404(PantallaTurnos, id=pantalla_id, is_active=True)
    hospital_settings = GeneralSettings.load()

    # Get filters based on pantalla configuration - use IDs for reliable matching
    consultorios_filter = list(pantalla.consultorios.values_list('id', flat=True))
    cajas_filter = list(pantalla.cajas.values_list('number', flat=True))

    context = {
        'hospital_settings': hospital_settings,
        'hospital_name': hospital_settings.hospital_name if hospital_settings else 'MediCore Hospital',
        'pantalla': pantalla,
        'sala_name': pantalla.nombre,
        'consultorios_filter': json.dumps(consultorios_filter),
        'cajas_filter': json.dumps(cajas_filter),
        'mostrar_estadisticas': pantalla.mostrar_estadisticas,
    }

    # Choose template based on type
    if pantalla.tipo == TipoPantalla.CAJAS:
        return render(request, "kiosk/tv_display_cajas.html", context)
    elif pantalla.tipo == TipoPantalla.DOCTORES:
        return render(request, "kiosk/tv_display_doctors.html", context)
    elif pantalla.tipo == TipoPantalla.TECNICOS:
        # Technicians have their own template showing Farmacia, Lab, Radiologia
        return render(request, "kiosk/tv_display_tecnicos.html", context)
    elif pantalla.tipo == TipoPantalla.TODOS:
        # Show all areas (cajas + doctors + technicians)
        return render(request, "kiosk/tv_display.html", context)
    else:  # MIXTO (cajas + doctors)
        return render(request, "kiosk/tv_display.html", context)


def public_dashboard(request):
    from ui.models import GeneralSettings
    hospital_settings = GeneralSettings.load()
    context = {"hospital_settings": hospital_settings}
    if request.user.is_authenticated:
        staff_context = build_staff_context(request)
        if staff_context:
            context.update(staff_context)
    if request.method == "POST":
        from users.models import User
        username_or_email = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        remember = request.POST.get("remember")
        if not username_or_email or not password:
            messages.error(request, "Debes ingresar usuario y contrasena.")
            return render(request, "ui/public_dashboard.html", context)

        # Intentar autenticar con username
        user = authenticate(request, username=username_or_email, password=password)

        # Si falla, buscar por email e intentar con ese username
        if user is None and "@" in username_or_email:
            try:
                user_by_email = User.objects.get(email__iexact=username_or_email)
                user = authenticate(request, username=user_by_email.username, password=password)
            except User.DoesNotExist:
                pass

        if user is None:
            # Distinguir "contrasena mala" de "cuenta bloqueada" (no autorizada)
            try:
                from staff.models import EmploymentStatus
                u = User.objects.filter(username=username_or_email).first()
                if not u and "@" in username_or_email:
                    u = User.objects.filter(email__iexact=username_or_email).first()
                if u and u.check_password(password):
                    staff = getattr(u, 'staff_profile', None)
                    if not u.is_active or (staff and not staff.is_active):
                        messages.error(request, "Tu cuenta esta inactiva. Contacta al administrador.")
                    elif staff and staff.employment_status != EmploymentStatus.ACTIVE:
                        messages.error(request, "Tu cuenta no esta activa (estado laboral). Contacta al administrador.")
                    else:
                        messages.error(request, "Tu cuenta no tiene acceso. Contacta al administrador.")
                    return render(request, "ui/public_dashboard.html", context)
            except Exception:
                pass
            messages.error(request, "Usuario o contrasena invalidos.")
            return render(request, "ui/public_dashboard.html", context)
        login(request, user)
        # Configurar sesión según "Remember Me"
        if not remember:
            request.session.set_expiry(0)  # Expira al cerrar navegador
        # Redirigir según tipo de usuario
        if user.is_staff or user.is_superuser:
            return redirect("/admin/")
        from users.models import UserRole
        # Doctores van al portal de doctores
        if user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR):
            return redirect("doctor-dashboard")
        # Enfermeras van al portal de enfermeras
        if user.has_any_role(UserRole.NURSE, UserRole.HEAD_NURSE, UserRole.RECEPTION):
            return redirect("nurse-dashboard")
        # Tecnologos van al portal de tecnologos
        if user.has_any_role(UserRole.TECHNICIAN, UserRole.PHARMACIST):
            return redirect("tech-dashboard")
        return redirect("staff-home")
    return render(request, "ui/public_dashboard.html", context)


def password_reset_request(request):
    """Solicitar reset de contraseña."""
    from ui.models import GeneralSettings
    from users.models import User
    import secrets

    hospital_settings = GeneralSettings.load()
    context = {"hospital_settings": hospital_settings}

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        if not email:
            messages.error(request, "Debes ingresar un correo electronico.")
            return render(request, "ui/password_reset.html", context)

        user = User.objects.filter(email=email).first()
        if user:
            # Generar token y guardar
            token = secrets.token_urlsafe(32)
            user.password_reset_token = token
            user.password_reset_expires = timezone.now() + timezone.timedelta(hours=24)
            user.save(update_fields=["password_reset_token", "password_reset_expires"])
            # En producción aquí enviarías el email
            # Por ahora solo mostramos mensaje de éxito

        # Siempre mostrar éxito para no revelar si el email existe
        return redirect("password-reset-sent")

    return render(request, "ui/password_reset.html", context)


def password_reset_sent(request):
    """Confirmación de envío de reset."""
    from ui.models import GeneralSettings
    hospital_settings = GeneralSettings.load()
    return render(request, "ui/password_reset_sent.html", {"hospital_settings": hospital_settings})


def password_reset_confirm(request, token):
    """Confirmar y cambiar contraseña."""
    from ui.models import GeneralSettings
    from users.models import User

    hospital_settings = GeneralSettings.load()
    context = {"hospital_settings": hospital_settings, "token": token}

    user = User.objects.filter(
        password_reset_token=token,
        password_reset_expires__gt=timezone.now()
    ).first()

    if not user:
        messages.error(request, "El enlace ha expirado o es invalido.")
        return redirect("password-reset")

    if request.method == "POST":
        password1 = request.POST.get("password1", "")
        password2 = request.POST.get("password2", "")

        if not password1 or len(password1) < 8:
            messages.error(request, "La contrasena debe tener al menos 8 caracteres.")
            return render(request, "ui/password_reset_confirm.html", context)

        if password1 != password2:
            messages.error(request, "Las contrasenas no coinciden.")
            return render(request, "ui/password_reset_confirm.html", context)

        user.set_password(password1)
        user.password_reset_token = None
        user.password_reset_expires = None
        user.save()

        messages.success(request, "Contrasena actualizada correctamente. Ahora puedes iniciar sesion.")
        return redirect("/")

    return render(request, "ui/password_reset_confirm.html", context)


def dashboard_data(request):
    context = {}
    if request.user.is_authenticated:
        staff_context = build_staff_context(request)
        if staff_context:
            context.update(staff_context)
    from datetime import date
    today = date.today()
    now = datetime.now()
    department = context.get("department")
    department_id = department.id if department else None
    is_admin_view = context.get("role_code") in ("ADMIN", "ADMINISTRATIVE")
    is_public = not bool(context)

    episode_filter = {}
    ticket_filter = {}
    if department_id:
        episode_filter["department_id"] = department_id
        ticket_filter["department_id"] = department_id

    active_patients_today = (
        CareEpisode.objects.filter(started_at__date=today, **episode_filter)
        .values_list("patient_id", flat=True)
        .distinct()
        .count()
    )
    if not active_patients_today:
        active_patients_today = (
            QueueTicket.objects.filter(ticket_date=today, patient_id__isnull=False, **ticket_filter)
            .values_list("patient_id", flat=True)
            .distinct()
            .count()
        )

    open_episodes = CareEpisode.objects.filter(
        status__in=[EpisodeStatus.WAITING, EpisodeStatus.IN_PROGRESS],
        **episode_filter,
    ).count()

    waits = QueueTicket.objects.filter(ticket_date=today, called_at__isnull=False, **ticket_filter).annotate(
        wait=ExpressionWrapper(F("called_at") - F("created_at"), output_field=DurationField())
    )
    avg_wait_delta = waits.aggregate(avg=Avg("wait"))["avg"]
    avg_wait_minutes = round(avg_wait_delta.total_seconds() / 60, 1) if avg_wait_delta else 0

    shift_room_filter = {"status": StaffShiftStatus.IN_PROGRESS, "room_id__isnull": False}
    if department_id:
        shift_room_filter["department_id"] = department_id
    active_consult_rooms = (
        DepartmentStaffShift.objects.filter(**shift_room_filter)
        .values_list("room_id", flat=True)
        .distinct()
        .count()
    )

    if department_id:
        departments = list(Department.objects.filter(is_active=True, id=department_id).values("id", "name", "code"))
    else:
        departments = list(Department.objects.filter(is_active=True).values("id", "name", "code"))
    departments_map = {item["code"]: item for item in departments}

    def department_stats(department_id):
        waiting = QueueTicket.objects.filter(department_id=department_id, status=QueueStatus.WAITING).count()
        in_attention = QueueTicket.objects.filter(
            department_id=department_id,
            status__in=[QueueStatus.CALLED, QueueStatus.IN_SERVICE],
        ).count()
        staff_active = DepartmentStaffShift.objects.filter(
            department_id=department_id,
            starts_at__lte=now,
            ends_at__gte=now,
            status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS],
        ).count()
        waits = QueueTicket.objects.filter(
            department_id=department_id, ticket_date=today, called_at__isnull=False
        ).annotate(wait=ExpressionWrapper(F("called_at") - F("created_at"), output_field=DurationField()))
        avg_delta = waits.aggregate(avg=Avg("wait"))["avg"]
        avg_minutes = round(avg_delta.total_seconds() / 60, 1) if avg_delta else 0
        load_score = waiting + in_attention
        if load_score >= 15:
            status = "high"
        elif load_score >= 6:
            status = "medium"
        else:
            status = "low"
        return {
            "waiting": waiting,
            "in_attention": in_attention,
            "staff_active": staff_active,
            "avg_wait": avg_minutes,
            "status": status,
        }

    cards = []

    def push_card(title, code=None, data=None):
        payload = {"title": title}
        payload.update(data or {})
        cards.append(payload)

    if "emergencias" in departments_map:
        emergency = departments_map["emergencias"]
        push_card("Emergencias", data=department_stats(emergency["id"]))

    outpatient_stats = {
        "waiting": CareEpisode.objects.filter(
            episode_type="OUTPATIENT",
            status=EpisodeStatus.WAITING,
            **episode_filter,
        ).count(),
        "in_attention": CareEpisode.objects.filter(
            episode_type="OUTPATIENT",
            status=EpisodeStatus.IN_PROGRESS,
            **episode_filter,
        ).count(),
        "staff_active": DepartmentStaffShift.objects.filter(
            starts_at__lte=now,
            ends_at__gte=now,
            status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS],
            **episode_filter,
        ).count(),
        "avg_wait": avg_wait_minutes,
        "status": "low",
    }
    push_card("Consulta externa", data=outpatient_stats)

    waiting_total = QueueTicket.objects.filter(status=QueueStatus.WAITING, ticket_date=today, **ticket_filter).count()
    in_attention_total = QueueTicket.objects.filter(
        status__in=[QueueStatus.CALLED, QueueStatus.IN_SERVICE], ticket_date=today, **ticket_filter
    ).count()
    desk_active = DeskAssignment.objects.filter(is_active=True, **ticket_filter).count()
    caja_status = "high" if waiting_total >= 15 else "medium" if waiting_total >= 6 else "low"
    push_card(
        "Caja",
        data={
            "waiting": waiting_total,
            "in_attention": in_attention_total,
            "staff_active": desk_active,
            "avg_wait": avg_wait_minutes,
            "status": caja_status,
        },
    )

    if "laboratorio" in departments_map:
        laboratorio = departments_map["laboratorio"]
        push_card("Laboratorio", data=department_stats(laboratorio["id"]))

    if "hospitalizacion" in departments_map:
        hosp = departments_map["hospitalizacion"]
        push_card("Hospitalizacion", data=department_stats(hosp["id"]))
    else:
        hosp_stats = {
            "waiting": CareEpisode.objects.filter(
                episode_type="HOSPITALIZATION", status=EpisodeStatus.WAITING
            ).count(),
            "in_attention": CareEpisode.objects.filter(
                episode_type="HOSPITALIZATION", status=EpisodeStatus.IN_PROGRESS
            ).count(),
            "staff_active": DepartmentStaffShift.objects.filter(
                starts_at__lte=now,
                ends_at__gte=now,
                status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS],
            ).count(),
            "avg_wait": avg_wait_minutes,
            "status": "medium",
        }
        push_card("Hospitalizacion", data=hosp_stats)

    desks = []
    desk_queryset = ServiceDesk.objects.filter(is_active=True)
    if department_id:
        desk_queryset = desk_queryset.filter(department_id=department_id)
    for desk in desk_queryset.select_related("department"):
        assignment = DeskAssignment.objects.filter(desk=desk, is_active=True).select_related("staff").first()
        current_ticket = QueueTicket.objects.filter(
            desk=desk, status__in=[QueueStatus.CALLED, QueueStatus.IN_SERVICE]
        ).order_by("-called_at").first()
        status = "Libre"
        if assignment:
            status = "Atendiendo"
        desks.append(
            {
                "name": f"Caja {desk.code}",
                "status": status,
                "ticket": "" if is_public else (current_ticket.ticket_label if current_ticket else ""),
            }
        )

    consult_rooms = []
    for unit in DepartmentUnit.objects.filter(is_active=True).select_related("department"):
        pass
    from departments.models import DepartmentRoom, RoomType

    rooms = DepartmentRoom.objects.filter(is_active=True, room_type=RoomType.CONSULT_ROOM)
    if department_id:
        rooms = rooms.filter(department_id=department_id)
    rooms = rooms.order_by("name")[:10]
    for room in rooms:
        active_shift = DepartmentStaffShift.objects.filter(
            room=room,
            starts_at__lte=now,
            ends_at__gte=now,
            status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS],
        ).select_related("staff").first()
        consult_rooms.append(
            {
                "name": room.name,
                "status": "Ocupado" if active_shift else "Libre",
                "detail": "" if is_public else (active_shift.staff.__str__() if active_shift else ""),
            }
        )

    timeline = []
    open_items = CareEpisode.objects.select_related("patient").filter(
        status__in=[EpisodeStatus.WAITING, EpisodeStatus.IN_PROGRESS],
        **episode_filter,
    )[:6]
    for item in open_items:
        timeline.append(
            {
                "patient": f"{item.patient.first_name} {item.patient.last_name}" if is_admin_view else "Paciente",
                "status": item.status,
            }
        )

    response = {
        "now": now.isoformat(),
        "metrics": {
            "active_patients_today": active_patients_today,
            "open_episodes": open_episodes,
            "avg_wait": avg_wait_minutes,
            "active_consult_rooms": active_consult_rooms,
        },
        "departments": cards,
        "desks": desks,
        "consult_rooms": consult_rooms,
        "timeline": timeline,
    }
    return JsonResponse(response)


@login_required(login_url="/")
def admin_settings_general(request):
    """Admin view for general settings configuration."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import GeneralSettings

    settings_obj = GeneralSettings.load()

    if request.method == "POST":
        settings_obj.hospital_name = request.POST.get("hospital_name", settings_obj.hospital_name)
        settings_obj.email_address = request.POST.get("email_address", settings_obj.email_address)
        settings_obj.phone_number = request.POST.get("phone_number", settings_obj.phone_number)
        settings_obj.address = request.POST.get("address", settings_obj.address)
        settings_obj.time_zone = request.POST.get("time_zone", settings_obj.time_zone)
        settings_obj.date_format = request.POST.get("date_format", settings_obj.date_format)
        settings_obj.currency = request.POST.get("currency", settings_obj.currency)
        settings_obj.language = request.POST.get("language", settings_obj.language)

        # Appointment hours configuration
        open_hour = request.POST.get("appointments_open_hour")
        close_hour = request.POST.get("appointments_close_hour")
        if open_hour:
            settings_obj.appointments_open_hour = int(open_hour)
        if close_hour:
            settings_obj.appointments_close_hour = int(close_hour)

        # Laboratory hours configuration
        lab_open = request.POST.get("lab_open_hour")
        lab_close = request.POST.get("lab_close_hour")
        if lab_open:
            settings_obj.lab_open_hour = int(lab_open)
        if lab_close:
            settings_obj.lab_close_hour = int(lab_close)

        # Hospital building configuration
        hospital_floors = request.POST.get("hospital_floors")
        if hospital_floors:
            settings_obj.hospital_floors = int(hospital_floors)

        if "hospital_logo" in request.FILES:
            settings_obj.hospital_logo = request.FILES["hospital_logo"]

        settings_obj.save()
        messages.success(request, "Configuracion guardada correctamente.")
        return redirect("admin-settings-general")

    context = {
        "title": "General Settings",
        "settings": settings_obj,
        "time_zone_choices": GeneralSettings.TIME_ZONE_CHOICES,
        "date_format_choices": GeneralSettings.DATE_FORMAT_CHOICES,
        "currency_choices": GeneralSettings.CURRENCY_CHOICES,
        "language_choices": GeneralSettings.LANGUAGE_CHOICES,
        "hour_choices": list(range(0, 24)),
        "active_nav": "config_general",
    }
    return render(request, "admin/settings/general.html", context)


@login_required(login_url="/")
def admin_settings_cajas(request):
    """Admin view for reception desk (caja) configuration."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import Caja, CajaAssignment
    from django.utils import timezone

    today = timezone.now().date()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create":
            from departments.models import Department
            number = request.POST.get("number")
            name = request.POST.get("name", "")
            location = request.POST.get("location", "")
            description = request.POST.get("description", "")
            department_id = request.POST.get("department")

            if number:
                try:
                    department = None
                    if department_id:
                        department = Department.objects.filter(id=department_id).first()
                    Caja.objects.create(
                        number=int(number),
                        name=name,
                        location=location,
                        description=description,
                        department=department,
                        is_active=True
                    )
                except Exception:
                    pass

        elif action == "update":
            from departments.models import Department
            caja_id = request.POST.get("caja_id")
            if caja_id:
                try:
                    caja = Caja.objects.get(id=caja_id)
                    caja.number = int(request.POST.get("number", caja.number))
                    caja.name = request.POST.get("name", caja.name)
                    caja.location = request.POST.get("location", caja.location)
                    caja.description = request.POST.get("description", caja.description)
                    caja.is_active = request.POST.get("is_active") == "on"
                    department_id = request.POST.get("department")
                    if department_id:
                        caja.department = Department.objects.filter(id=department_id).first()
                    else:
                        caja.department = None
                    caja.save()
                except Exception:
                    pass

        elif action == "delete":
            caja_id = request.POST.get("caja_id")
            if caja_id:
                try:
                    Caja.objects.filter(id=caja_id).delete()
                except Exception:
                    pass

        return redirect("admin-settings-cajas")

    from departments.models import Department

    cajas = Caja.objects.all().select_related('department').order_by("department__name", "number")

    # Get today's assignments for each caja
    for caja in cajas:
        caja.today_assignment = CajaAssignment.objects.filter(
            caja=caja,
            date=today,
            is_active=True
        ).select_related("user").first()

    # Group cajas by department
    departments_with_cajas = {}
    no_department_cajas = []

    for caja in cajas:
        if caja.department:
            dept_name = caja.department.name
            if dept_name not in departments_with_cajas:
                departments_with_cajas[dept_name] = []
            departments_with_cajas[dept_name].append(caja)
        else:
            no_department_cajas.append(caja)

    # Get all departments for assignment
    all_departments = Department.objects.filter(is_active=True).order_by('name')

    context = {
        "title": "Cajas de Recepcion",
        "cajas": cajas,
        "departments_with_cajas": departments_with_cajas,
        "no_department_cajas": no_department_cajas,
        "all_departments": all_departments,
        "active_nav": "config_cajas",
    }
    return render(request, "admin/settings/cajas.html", context)


@login_required(login_url="/")
def admin_settings_consultorios(request):
    """Admin view for consulting rooms (consultorios) configuration."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from departments.models import Department, DepartmentUnit, DepartmentRoom, RoomType
    from staff.models import MedicalStaff, StaffType

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create":
            department_id = request.POST.get("department")
            unit_id = request.POST.get("unit")
            name = request.POST.get("name", "").strip()
            room_number_str = request.POST.get("room_number", "")
            floor_str = request.POST.get("floor", "")
            room_type = request.POST.get("room_type", RoomType.CONSULT_ROOM)
            assigned_doctor_id = request.POST.get("assigned_doctor") or request.POST.get("assigned_technician")
            notes = request.POST.get("notes", "")

            # Convert to integers
            room_number = int(room_number_str) if room_number_str and room_number_str.isdigit() else None
            floor = int(floor_str) if floor_str and floor_str.isdigit() else None

            # Types that don't require department
            types_without_dept = [RoomType.PHARMACY, RoomType.LAB, RoomType.IMAGING]
            requires_dept = room_type not in [t.value for t in types_without_dept]

            if name and (department_id or not requires_dept):
                try:
                    department = Department.objects.get(id=department_id) if department_id else None
                    unit = DepartmentUnit.objects.filter(id=unit_id).first() if unit_id else None
                    assigned_doctor = MedicalStaff.objects.filter(id=assigned_doctor_id).first() if assigned_doctor_id else None

                    # Validate room_type is one of the allowed types
                    allowed_types = [RoomType.CONSULT_ROOM, RoomType.LAB, RoomType.IMAGING, RoomType.PHARMACY, RoomType.TRIAGE, RoomType.OBSERVATION]
                    if room_type not in [t.value for t in allowed_types]:
                        room_type = RoomType.CONSULT_ROOM

                    DepartmentRoom.objects.create(
                        department=department,
                        unit=unit,
                        name=name,
                        room_number=room_number,
                        floor=floor,
                        room_type=room_type,
                        assigned_doctor=assigned_doctor,
                        notes=notes,
                        is_active=True
                    )
                except Exception as e:
                    import logging
                    logging.error(f"Error creating DepartmentRoom: {e}")

        elif action == "update":
            room_id = request.POST.get("room_id")
            if room_id:
                try:
                    room = DepartmentRoom.objects.get(id=room_id)
                    room.name = request.POST.get("name", room.name)

                    # Handle numeric fields
                    room_number_str = request.POST.get("room_number", "")
                    floor_str = request.POST.get("floor", "")
                    room.room_number = int(room_number_str) if room_number_str and room_number_str.isdigit() else None
                    room.floor = int(floor_str) if floor_str and floor_str.isdigit() else None

                    room.notes = request.POST.get("notes", room.notes)
                    room.is_active = request.POST.get("is_active") == "on"

                    # Handle room_type update first (needed to check if dept is required)
                    room_type = request.POST.get("room_type")
                    allowed_types = [RoomType.CONSULT_ROOM, RoomType.LAB, RoomType.IMAGING, RoomType.PHARMACY, RoomType.TRIAGE, RoomType.OBSERVATION]
                    if room_type and room_type in [t.value for t in allowed_types]:
                        room.room_type = room_type

                    # Handle department (optional for some types)
                    department_id = request.POST.get("department")
                    types_without_dept = [RoomType.PHARMACY, RoomType.LAB, RoomType.IMAGING]
                    if department_id:
                        room.department = Department.objects.get(id=department_id)
                    elif room.room_type in [t.value for t in types_without_dept]:
                        room.department = None

                    unit_id = request.POST.get("unit")
                    room.unit = DepartmentUnit.objects.filter(id=unit_id).first() if unit_id else None

                    assigned_doctor_id = request.POST.get("assigned_doctor") or request.POST.get("assigned_technician")
                    room.assigned_doctor = MedicalStaff.objects.filter(id=assigned_doctor_id).first() if assigned_doctor_id else None

                    room.save()
                except Exception:
                    pass

        elif action == "delete":
            room_id = request.POST.get("room_id")
            if room_id:
                try:
                    DepartmentRoom.objects.filter(id=room_id).delete()
                except Exception:
                    pass

        return redirect("admin-settings-consultorios")

    # Allowed room types for areas de atencion
    allowed_room_types = [
        RoomType.CONSULT_ROOM, RoomType.LAB, RoomType.IMAGING,
        RoomType.PHARMACY, RoomType.TRIAGE, RoomType.OBSERVATION
    ]

    # Get all areas de atencion (consulting rooms, labs, imaging, etc.)
    consultorios = DepartmentRoom.objects.filter(
        room_type__in=[t.value for t in allowed_room_types]
    ).select_related('department', 'unit', 'assigned_doctor__user').order_by("department__name", "floor", "room_number")

    # Group by department
    departments_with_rooms = {}
    no_department_rooms = []

    for room in consultorios:
        if room.department:
            dept_name = room.department.name
            if dept_name not in departments_with_rooms:
                departments_with_rooms[dept_name] = []
            departments_with_rooms[dept_name].append(room)
        else:
            no_department_rooms.append(room)

    # Get all departments and units for forms
    all_departments = Department.objects.filter(is_active=True).order_by('name')
    all_units = DepartmentUnit.objects.filter(is_active=True).select_related('department').order_by('department__name', 'name')
    all_doctors = MedicalStaff.objects.filter(
        is_active=True,
        staff_type=StaffType.DOCTOR
    ).select_related('user').order_by('user__first_name', 'user__last_name')
    all_technicians = MedicalStaff.objects.filter(
        is_active=True,
        staff_type=StaffType.TECHNICIAN
    ).select_related('user').order_by('user__first_name', 'user__last_name')

    # Room type choices for the form
    room_type_choices = [
        (RoomType.CONSULT_ROOM.value, "Consultorio Medico"),
        (RoomType.LAB.value, "Laboratorio"),
        (RoomType.IMAGING.value, "Imagen / Radiologia"),
        (RoomType.PHARMACY.value, "Farmacia"),
        (RoomType.TRIAGE.value, "Triage"),
        (RoomType.OBSERVATION.value, "Observacion"),
    ]

    context = {
        "title": "Areas de Atencion",
        "consultorios": consultorios,
        "room_type_choices": room_type_choices,
        "departments_with_rooms": departments_with_rooms,
        "no_department_rooms": no_department_rooms,
        "all_departments": all_departments,
        "all_units": all_units,
        "all_doctors": all_doctors,
        "all_technicians": all_technicians,
        "active_nav": "config_consultorios",
    }
    return render(request, "admin/settings/consultorios.html", context)


@login_required(login_url="/")
def admin_settings_pantallas(request):
    """Admin view for waiting room screen (pantallas) configuration."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import PantallaTurnos, TipoPantalla, Caja
    from departments.models import DepartmentRoom, RoomType, Department

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create":
            nombre = request.POST.get("nombre", "").strip()
            tipo = request.POST.get("tipo", TipoPantalla.DOCTORES)
            departamento_id = request.POST.get("departamento")
            consultorios_ids = request.POST.getlist("consultorios")
            cajas_ids = request.POST.getlist("cajas")
            mostrar_estadisticas = request.POST.get("mostrar_estadisticas") == "on"
            orden = request.POST.get("orden", 0)

            if nombre:
                try:
                    departamento = None
                    if departamento_id:
                        departamento = Department.objects.filter(id=departamento_id).first()
                    pantalla = PantallaTurnos.objects.create(
                        nombre=nombre,
                        departamento=departamento,
                        tipo=tipo,
                        mostrar_estadisticas=mostrar_estadisticas,
                        orden=int(orden) if orden else 0,
                        is_active=True
                    )
                    if consultorios_ids:
                        pantalla.consultorios.set(consultorios_ids)
                    if cajas_ids:
                        pantalla.cajas.set(cajas_ids)
                except Exception:
                    pass

        elif action == "update":
            pantalla_id = request.POST.get("pantalla_id")
            if pantalla_id:
                try:
                    pantalla = PantallaTurnos.objects.get(id=pantalla_id)
                    pantalla.nombre = request.POST.get("nombre", pantalla.nombre).strip()
                    departamento_id = request.POST.get("departamento")
                    if departamento_id:
                        pantalla.departamento = Department.objects.filter(id=departamento_id).first()
                    else:
                        pantalla.departamento = None
                    pantalla.tipo = request.POST.get("tipo", pantalla.tipo)
                    pantalla.mostrar_estadisticas = request.POST.get("mostrar_estadisticas") == "on"
                    pantalla.is_active = request.POST.get("is_active") == "on"
                    orden = request.POST.get("orden", 0)
                    pantalla.orden = int(orden) if orden else 0
                    pantalla.save()

                    consultorios_ids = request.POST.getlist("consultorios")
                    cajas_ids = request.POST.getlist("cajas")
                    pantalla.consultorios.set(consultorios_ids)
                    pantalla.cajas.set(cajas_ids)
                except Exception:
                    pass

        elif action == "delete":
            pantalla_id = request.POST.get("pantalla_id")
            if pantalla_id:
                try:
                    PantallaTurnos.objects.filter(id=pantalla_id).delete()
                except Exception:
                    pass

        return redirect("admin-settings-pantallas")

    # Get all pantallas grouped by department
    pantallas = PantallaTurnos.objects.select_related("departamento").prefetch_related("consultorios", "cajas").order_by("departamento__name", "orden", "nombre")

    # Get available areas (consultorios, labs, imaging, etc.)
    areas_tipos = ["CONSULT_ROOM", "LAB", "IMAGING", "PHARMACY", "TRIAGE", "OBSERVATION"]
    consultorios = DepartmentRoom.objects.filter(
        room_type__in=areas_tipos,
        is_active=True
    ).select_related("department", "assigned_doctor").order_by("department__name", "room_number")

    cajas = Caja.objects.filter(is_active=True).order_by("number")

    # Get all departments
    departamentos = Department.objects.filter(is_active=True).order_by("name")

    context = {
        "title": "Pantallas de Turnos",
        "pantallas": pantallas,
        "consultorios": consultorios,
        "cajas": cajas,
        "departamentos": departamentos,
        "tipos_pantalla": TipoPantalla.choices,
        "active_nav": "config_pantallas",
    }
    return render(request, "admin/settings/pantallas.html", context)


@login_required(login_url="/")
def admin_settings_operations(request):
    """Admin view for operations settings configuration."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    departments = Department.objects.filter(is_active=True).order_by("name")
    units = DepartmentUnit.objects.filter(is_active=True).select_related("department").order_by("department__name", "name")

    context = {
        "title": "Operaciones",
        "departments": departments,
        "units": units,
        "active_nav": "config_operaciones",
    }
    return render(request, "admin/settings/operations.html", context)


@login_required(login_url="/")
def admin_settings_billing(request):
    """Admin view for billing settings configuration."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import GeneralSettings, BillingSettings, ServiceCharge, ServiceCategory

    general_settings = GeneralSettings.load()
    billing_settings = BillingSettings.load()

    # Group services by category with calculated prices
    services_by_category = {}
    for cat_code, cat_name in ServiceCategory.choices:
        cat_services = ServiceCharge.objects.filter(is_active=True, category=cat_code).order_by("name")
        if cat_services.exists():
            services_list = []
            for service in cat_services:
                services_list.append({
                    "id": service.id,
                    "code": service.code,
                    "name": service.name,
                    "base_amount": service.base_amount,
                    "price_1": service.get_price(1),
                    "price_2": service.get_price(2),
                    "price_3": service.get_price(3),
                    "price_4": service.get_price(4),
                })
            services_by_category[cat_code] = {
                "name": cat_name,
                "services": services_list,
            }

    if request.method == "POST":
        # Invoice settings
        billing_settings.invoice_prefix = request.POST.get("invoice_prefix", billing_settings.invoice_prefix)
        billing_settings.invoice_next_number = int(request.POST.get("invoice_next_number", billing_settings.invoice_next_number))

        # Tax settings
        billing_settings.tax_enabled = request.POST.get("tax_enabled") == "on"
        billing_settings.tax_name = request.POST.get("tax_name", billing_settings.tax_name)
        billing_settings.tax_percentage = request.POST.get("tax_percentage", billing_settings.tax_percentage)

        # Payment terms
        billing_settings.payment_days = int(request.POST.get("payment_days", billing_settings.payment_days))
        billing_settings.late_fee_percentage = request.POST.get("late_fee_percentage", billing_settings.late_fee_percentage)

        # Payment methods
        billing_settings.accept_cash = request.POST.get("accept_cash") == "on"
        billing_settings.accept_card = request.POST.get("accept_card") == "on"
        billing_settings.accept_transfer = request.POST.get("accept_transfer") == "on"
        billing_settings.accept_check = request.POST.get("accept_check") == "on"

        # Price level and multipliers
        billing_settings.default_price_level = int(request.POST.get("default_price_level", billing_settings.default_price_level))
        billing_settings.level_1_multiplier = request.POST.get("level_1_multiplier", billing_settings.level_1_multiplier)
        billing_settings.level_2_multiplier = request.POST.get("level_2_multiplier", billing_settings.level_2_multiplier)
        billing_settings.level_3_multiplier = request.POST.get("level_3_multiplier", billing_settings.level_3_multiplier)
        billing_settings.level_4_multiplier = request.POST.get("level_4_multiplier", billing_settings.level_4_multiplier)

        # Discounts
        billing_settings.max_discount_percentage = request.POST.get("max_discount_percentage", billing_settings.max_discount_percentage)

        # Notes
        billing_settings.invoice_notes = request.POST.get("invoice_notes", billing_settings.invoice_notes)

        billing_settings.save()
        messages.success(request, "Configuración de facturación guardada correctamente.")
        return redirect("admin-settings-billing")

    context = {
        "title": "Facturación",
        "general_settings": general_settings,
        "billing": billing_settings,
        "services_by_category": services_by_category,
        "service_categories": ServiceCategory.choices,
        "price_level_choices": BillingSettings.PRICE_LEVEL_CHOICES,
        "active_nav": "config_facturacion",
    }
    return render(request, "admin/settings/billing.html", context)


@login_required(login_url="/")
def admin_add_service(request):
    """Add a new service charge."""
    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No autorizado"}, status=403)

    if request.method != "POST":
        return JsonResponse({"error": "Método no permitido"}, status=405)

    from ui.models import ServiceCharge, BillingSettings

    name = request.POST.get("name", "").strip()
    amount = request.POST.get("amount", "0")
    category = request.POST.get("category", "OTRO")
    code = request.POST.get("code", "").strip()

    if not name:
        return JsonResponse({"error": "El nombre es requerido"}, status=400)

    try:
        amount = float(amount)
        if amount < 0:
            return JsonResponse({"error": "El monto debe ser positivo"}, status=400)
    except ValueError:
        return JsonResponse({"error": "Monto inválido"}, status=400)

    service = ServiceCharge.objects.create(
        name=name,
        base_amount=amount,
        category=category,
        code=code,
    )

    # Calculate prices for all levels
    billing = BillingSettings.load()
    prices = {
        1: round(amount * float(billing.level_1_multiplier), 2),
        2: round(amount * float(billing.level_2_multiplier), 2),
        3: round(amount * float(billing.level_3_multiplier), 2),
        4: round(amount * float(billing.level_4_multiplier), 2),
    }

    return JsonResponse({
        "success": True,
        "service": {
            "id": service.id,
            "name": service.name,
            "code": service.code,
            "category": service.category,
            "base_amount": float(service.base_amount),
            "prices": prices,
        }
    })


@login_required(login_url="/")
def admin_update_service(request, service_id):
    """Update a service charge."""
    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No autorizado"}, status=403)

    if request.method != "POST":
        return JsonResponse({"error": "Método no permitido"}, status=405)

    from ui.models import ServiceCharge, BillingSettings

    try:
        service = ServiceCharge.objects.get(id=service_id)
    except ServiceCharge.DoesNotExist:
        return JsonResponse({"error": "Servicio no encontrado"}, status=404)

    name = request.POST.get("name", "").strip()
    amount = request.POST.get("amount", "0")
    category = request.POST.get("category")
    code = request.POST.get("code", "").strip()

    if not name:
        return JsonResponse({"error": "El nombre es requerido"}, status=400)

    try:
        amount = float(amount)
        if amount < 0:
            return JsonResponse({"error": "El monto debe ser positivo"}, status=400)
    except ValueError:
        return JsonResponse({"error": "Monto inválido"}, status=400)

    service.name = name
    service.base_amount = amount
    if category:
        service.category = category
    service.code = code
    service.save()

    # Calculate prices for all levels
    billing = BillingSettings.load()
    prices = {
        1: round(amount * float(billing.level_1_multiplier), 2),
        2: round(amount * float(billing.level_2_multiplier), 2),
        3: round(amount * float(billing.level_3_multiplier), 2),
        4: round(amount * float(billing.level_4_multiplier), 2),
    }

    return JsonResponse({
        "success": True,
        "service": {
            "id": service.id,
            "name": service.name,
            "code": service.code,
            "category": service.category,
            "base_amount": float(service.base_amount),
            "prices": prices,
        }
    })


@login_required(login_url="/")
def admin_delete_service(request, service_id):
    """Delete a service charge."""
    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No autorizado"}, status=403)

    from ui.models import ServiceCharge

    try:
        service = ServiceCharge.objects.get(id=service_id)
        service.delete()
        return JsonResponse({"success": True})
    except ServiceCharge.DoesNotExist:
        return JsonResponse({"error": "Servicio no encontrado"}, status=404)


@login_required(login_url="/")
def admin_settings_medical_options(request):
    """Admin view for configuring medical options (allergies, conditions, etc.)."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import MedicalOption, MedicalOptionCategory

    # Get all options grouped by category
    options_by_category = {}
    for cat_code, cat_name in MedicalOptionCategory.choices:
        options_by_category[cat_code] = {
            'name': cat_name,
            'options': list(MedicalOption.objects.filter(category=cat_code, is_active=True).order_by('order', 'name'))
        }

    context = {
        'options_by_category': options_by_category,
        'categories': MedicalOptionCategory.choices,
    }
    return render(request, "admin/settings/medical_options.html", context)


@login_required(login_url="/")
def admin_settings_roles(request):
    """Admin view for roles and permissions management."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from users.models import SystemRole, User, UserRole

    # Get all system roles with user count (ordered by creation)
    roles = SystemRole.objects.all().order_by("id")

    # Build roles list with user counts
    roles_data = []
    # Create a dict for base role display names
    role_display_map = dict(UserRole.choices)
    for role in roles:
        user_count = User.objects.filter(role=role.code).count()
        roles_data.append({
            "id": role.id,
            "code": role.code,
            "name": role.name,
            "description": role.description,
            "base_role": role.base_role or "",
            "base_role_display": role_display_map.get(role.base_role, "") if role.base_role else "",
            "is_active": role.is_active,
            "created_at": role.created_at,
            "user_count": user_count,
        })

    # Filter to only show the 8 main roles (exclude legacy roles)
    legacy_roles = {"PHARMACIST", "ADMINISTRATIVE", "EMERGENCY_DOCTOR"}
    main_role_choices = [(code, label) for code, label in UserRole.choices if code not in legacy_roles]

    context = {
        "title": "Permisos",
        "roles": roles_data,
        "roles_count": len(roles_data),
        "role_choices": main_role_choices,
        "active_nav": "config_roles",
    }
    return render(request, "admin/settings/roles.html", context)


@login_required(login_url="/")
def admin_settings_users(request):
    """Admin view for users management."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from users.models import User, UserRole, SystemRole
    from staff.models import Employee

    # Get all users for the users table
    users = User.objects.all().order_by("-date_joined")

    # Build a map of role codes to names from SystemRole
    role_name_map = {role.code: role.name for role in SystemRole.objects.all()}
    # Also include UserRole display names as fallback
    role_name_map.update(dict(UserRole.choices))

    # Build users data with employee info
    users_data = []
    for user in users:
        employee = getattr(user, 'staff_profile', None)
        users_data.append({
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name or f"{user.first_name} {user.last_name}",
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "role": user.role,
            "role_display": role_name_map.get(user.role, user.role),
            "is_active": user.is_active,
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
            "date_joined": user.date_joined,
            "employee": employee,
        })

    # Get employees without user accounts (for add user modal)
    # Todos los empleados sin usuario pueden tener cuenta (con estado ACTIVE)
    from staff.models import EmploymentStatus
    available_employees = Employee.objects.filter(
        user__isnull=True,
        employment_status=EmploymentStatus.ACTIVE
    ).order_by('first_name', 'last_name')

    # Get all active SystemRoles for the role dropdown
    from users.models import SystemRole
    all_roles = SystemRole.objects.filter(is_active=True).order_by('name')
    role_choices = [(role.code, role.name) for role in all_roles]

    context = {
        "title": "Usuarios",
        "users": users_data,
        "users_count": len(users_data),
        "available_employees": available_employees,
        "role_choices": role_choices,
        "active_nav": "config_users",
    }
    return render(request, "admin/settings/users.html", context)


@login_required(login_url="/")
def api_check_username(request):
    """Verifica en vivo si un nombre de usuario ya esta en uso (sin crearlo)."""
    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({'error': 'Sin acceso'}, status=403)
    from users.models import User
    username = (request.GET.get('username') or '').strip()
    if not username:
        return JsonResponse({'available': None, 'message': ''})
    exists = User.objects.filter(username__iexact=username).exists()
    return JsonResponse({
        'available': not exists,
        'message': 'Disponible' if not exists else 'Ya esta en uso',
    })


@login_required(login_url="/")
def admin_create_user(request):
    """Create a new user from an employee."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    if request.method != "POST":
        return redirect("admin-settings-users")

    from users.models import User
    from staff.models import Employee

    employee_id = request.POST.get("employee_id")
    email = request.POST.get("email")
    role = request.POST.get("role")
    password = request.POST.get("password")
    password2 = request.POST.get("password2")
    display_name = request.POST.get("display_name", "")
    username = request.POST.get("username", "").strip()
    username_provided = bool(username)  # ¿lo escribio el admin explicitamente?
    is_active = request.POST.get("is_active") == "on"
    is_staff = request.POST.get("is_staff") == "on"
    is_superuser = request.POST.get("is_superuser") == "on"

    if not all([employee_id, role, password]):
        messages.error(request, "Empleado, rol y contraseña son obligatorios.")
        return redirect("admin-settings-users")

    # Validate passwords match
    if password != password2:
        messages.error(request, "Las contrasenas no coinciden.")
        return redirect("admin-settings-users")

    try:
        employee = Employee.objects.get(id=employee_id)

        # Check if employee already has a user
        if employee.user:
            messages.error(request, "Este empleado ya tiene un usuario asignado.")
            return redirect("admin-settings-users")

        # Validar requisitos para que el usuario pueda iniciar sesión
        from staff.models import EmploymentStatus
        warnings = []

        if not employee.document_id:
            warnings.append("El empleado no tiene Documento de Identidad configurado")

        if not employee.is_active:
            warnings.append("El empleado está marcado como inactivo")

        if employee.employment_status != EmploymentStatus.ACTIVE:
            status_display = employee.get_employment_status_display() if employee.employment_status else "No definido"
            warnings.append(f"El estado de empleo no es ACTIVO (actual: {status_display})")

        if warnings:
            error_msg = "No se puede crear el usuario. El empleado no podrá iniciar sesión porque:\n• " + "\n• ".join(warnings)
            messages.error(request, error_msg)
            return redirect("admin-settings-users")

        # Create username if not provided
        if not username:
            if email:
                username = email.split("@")[0]
            elif employee.document_id:
                username = employee.document_id
            else:
                username = f"{employee.first_name.lower()}.{employee.last_name.lower()}".replace(" ", "")

        # El username es unico: cada usuario tiene el suyo para iniciar sesion.
        if User.objects.filter(username__iexact=username).exists():
            if username_provided:
                # Si el admin lo escribio, no lo cambiamos en silencio: avisamos.
                messages.error(
                    request,
                    f"El nombre de usuario '{username}' ya esta en uso. "
                    f"Cada usuario debe tener uno unico; elige otro."
                )
                return redirect("admin-settings-users")
            # Si se genero automaticamente, buscar uno libre con sufijo numerico.
            base_username = username
            counter = 1
            while User.objects.filter(username__iexact=username).exists():
                username = f"{base_username}{counter}"
                counter += 1

        # Create the user
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=employee.first_name,
            last_name=employee.last_name,
            role=role,
            is_active=is_active,
            is_staff=is_staff or role in ["SUPERUSER", "ADMIN"],
            is_superuser=is_superuser or role == "SUPERUSER",
        )

        # Set display_name
        user.display_name = display_name
        user.save()

        # Link user to employee (use update to avoid full validation)
        from staff.models import MedicalStaff
        MedicalStaff.objects.filter(pk=employee.pk).update(user=user)

        messages.success(request, f"Usuario '{username}' creado exitosamente.")

    except Employee.DoesNotExist:
        messages.error(request, "Empleado no encontrado.")
    except Exception as e:
        messages.error(request, f"Error al crear usuario: {str(e)}")

    return redirect("admin-settings-users")


@login_required(login_url="/")
def admin_update_user(request):
    """Update an existing user."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    if request.method != "POST":
        return redirect("admin-settings-users")

    from users.models import User

    user_id = request.POST.get("user_id")
    first_name = request.POST.get("first_name")
    last_name = request.POST.get("last_name")
    email = request.POST.get("email")
    role = request.POST.get("role")
    display_name = request.POST.get("display_name", "")
    password = request.POST.get("password", "")
    password2 = request.POST.get("password2", "")
    is_active = request.POST.get("is_active") == "on"
    is_staff = request.POST.get("is_staff") == "on"
    is_superuser = request.POST.get("is_superuser") == "on"

    if not all([user_id, first_name, last_name, email, role]):
        messages.error(request, "Todos los campos son obligatorios.")
        return redirect("admin-settings-users")

    # Validate passwords match if changing password
    if password and password != password2:
        messages.error(request, "Las contrasenas no coinciden.")
        return redirect("admin-settings-users")

    try:
        user = User.objects.get(id=user_id)

        # Prevent editing superuser status via this form if not superuser
        if user.is_superuser and not request.user.is_superuser:
            messages.error(request, "No puedes editar un superusuario.")
            return redirect("admin-settings-users")

        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.role = role
        user.is_active = is_active
        user.is_staff = is_staff or role in ["SUPERUSER", "ADMIN"]

        # Only allow superuser to set superuser status
        if request.user.is_superuser:
            new_superuser_status = is_superuser or role == "SUPERUSER"
            # Prevent removing last superuser
            if user.is_superuser and not new_superuser_status:
                superuser_count = User.objects.filter(is_superuser=True).count()
                if superuser_count <= 1:
                    messages.error(request, "No puedes quitar el estado de superusuario al ultimo superusuario.")
                    return redirect("admin-settings-users")
            user.is_superuser = new_superuser_status

        # Set display_name
        user.display_name = display_name

        # Change password if provided
        if password:
            user.set_password(password)

        user.save()

        messages.success(request, f"Usuario '{user.username}' actualizado exitosamente.")

    except User.DoesNotExist:
        messages.error(request, "Usuario no encontrado.")
    except Exception as e:
        messages.error(request, f"Error al actualizar usuario: {str(e)}")

    return redirect("admin-settings-users")


@login_required(login_url="/")
def admin_delete_user(request):
    """Delete a user."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from users.models import User

    user_id = request.GET.get("user_id")

    if not user_id:
        messages.error(request, "ID de usuario no proporcionado.")
        return redirect("admin-settings-users")

    try:
        user = User.objects.get(id=user_id)

        # Prevent deleting yourself
        if user.id == request.user.id:
            messages.error(request, "No puedes eliminarte a ti mismo.")
            return redirect("admin-settings-users")

        # Prevent deleting last admin/superuser
        if user.is_superuser or user.is_staff:
            from django.db.models import Q
            remaining_admins = User.objects.filter(
                Q(is_superuser=True) | Q(is_staff=True)
            ).exclude(pk=user.pk).count()
            if remaining_admins == 0:
                messages.error(request, "No puedes eliminar el ultimo administrador. Debe haber al menos uno.")
                return redirect("admin-settings-users")

        # Only superusers can delete other admins or superusers
        if not request.user.is_superuser:
            if user.is_staff or user.is_superuser:
                messages.error(request, "Solo superusuarios pueden eliminar administradores.")
                return redirect("admin-settings-users")

        username = user.username
        user.delete()
        messages.success(request, f"Usuario '{username}' eliminado exitosamente.")

    except User.DoesNotExist:
        messages.error(request, "Usuario no encontrado.")
    except Exception as e:
        messages.error(request, f"Error al eliminar usuario: {str(e)}")

    return redirect("admin-settings-users")


@login_required(login_url="/")
def admin_reset_password(request):
    """Reset password for a user."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    if request.method != "POST":
        return redirect("admin-settings-users")

    from users.models import User

    user_id = request.POST.get("user_id")
    password = request.POST.get("password")
    password2 = request.POST.get("password2")

    if not all([user_id, password, password2]):
        messages.error(request, "Todos los campos son obligatorios.")
        return redirect("admin-settings-users")

    if password != password2:
        messages.error(request, "Las contrasenas no coinciden.")
        return redirect("admin-settings-users")

    if len(password) < 8:
        messages.error(request, "La contrasena debe tener al menos 8 caracteres.")
        return redirect("admin-settings-users")

    try:
        user = User.objects.get(id=user_id)

        # Only superusers can reset other admin/superuser passwords
        if not request.user.is_superuser:
            if user.is_superuser or user.is_staff:
                messages.error(request, "Solo superusuarios pueden cambiar contrasenas de administradores.")
                return redirect("admin-settings-users")

        user.set_password(password)
        user.save()
        messages.success(request, f"Contrasena de '{user.username}' restablecida exitosamente.")

    except User.DoesNotExist:
        messages.error(request, "Usuario no encontrado.")
    except Exception as e:
        messages.error(request, f"Error al restablecer contrasena: {str(e)}")

    return redirect("admin-settings-users")


@login_required(login_url="/")
def admin_create_role(request):
    """Create a new system role."""
    if not request.user.is_superuser:
        return HttpResponseForbidden("Solo superusuarios pueden crear roles.")

    if request.method != "POST":
        return redirect("admin-settings-roles")

    from users.models import SystemRole
    import re

    name = request.POST.get("name", "").strip()
    base_role = request.POST.get("base_role", "").strip() or None
    description = request.POST.get("description", "")

    if not name:
        messages.error(request, "El nombre es obligatorio.")
        return redirect("admin-settings-roles")

    # Generate code from name (uppercase, replace spaces/special chars with underscore)
    code = re.sub(r'[^A-Za-z0-9]+', '_', name).upper().strip('_')

    # Ensure code is unique
    base_code = code
    counter = 1
    while SystemRole.objects.filter(code=code).exists():
        code = f"{base_code}_{counter}"
        counter += 1

    try:
        SystemRole.objects.create(
            code=code,
            name=name,
            base_role=base_role,
            description=description,
            is_active=True,
        )
        messages.success(request, f"Rol '{name}' creado exitosamente.")
    except Exception as e:
        messages.error(request, f"Error al crear rol: {str(e)}")

    return redirect("admin-settings-roles")


@login_required(login_url="/")
def admin_update_role(request):
    """Update an existing system role."""
    if not request.user.is_superuser:
        return HttpResponseForbidden("Solo superusuarios pueden editar roles.")

    if request.method != "POST":
        return redirect("admin-settings-roles")

    from users.models import SystemRole

    role_id = request.POST.get("role_id")
    name = request.POST.get("name")
    base_role = request.POST.get("base_role", "").strip() or None
    description = request.POST.get("description", "")
    is_active = request.POST.get("is_active") == "on"

    if not all([role_id, name]):
        messages.error(request, "ID y nombre son obligatorios.")
        return redirect("admin-settings-roles")

    try:
        role = SystemRole.objects.get(id=role_id)
        role.name = name
        role.base_role = base_role
        role.description = description
        role.is_active = is_active
        role.save()
        messages.success(request, f"Rol '{name}' actualizado exitosamente.")
    except SystemRole.DoesNotExist:
        messages.error(request, "Rol no encontrado.")
    except Exception as e:
        messages.error(request, f"Error al actualizar rol: {str(e)}")

    return redirect("admin-settings-roles")


@login_required(login_url="/")
def admin_delete_role(request):
    """Delete a system role."""
    if not request.user.is_superuser:
        return HttpResponseForbidden("Solo superusuarios pueden eliminar roles.")

    from users.models import SystemRole, User

    role_id = request.GET.get("role_id")

    if not role_id:
        messages.error(request, "ID de rol no proporcionado.")
        return redirect("admin-settings-roles")

    try:
        role = SystemRole.objects.get(id=role_id)
        role_name = role.name
        role_code = role.code

        # Count users with this role (for info message)
        user_count = User.objects.filter(role=role_code).count()

        # Delete the role
        role.delete()

        if user_count > 0:
            messages.success(request, f"Rol '{role_name}' eliminado. {user_count} usuario(s) tenian este rol asignado.")
        else:
            messages.success(request, f"Rol '{role_name}' eliminado exitosamente.")

    except SystemRole.DoesNotExist:
        messages.error(request, "Rol no encontrado.")
    except Exception as e:
        messages.error(request, f"Error al eliminar rol: {str(e)}")

    return redirect("admin-settings-roles")


@login_required(login_url="/")
def admin_role_permissions(request, role_id):
    """Manage permissions for a specific role."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from users.models import (
        SystemRole, RolePermission, PermissionModule,
        PermissionCategory, MODULE_CATEGORIES, MODULE_DESCRIPTIONS,
        SUPERUSER_ONLY_MODULES, DEFAULT_ROLE_PERMISSIONS
    )
    from departments.models import Department, DepartmentRolePermission, DepartmentPermissionCode

    try:
        role = SystemRole.objects.get(id=role_id)
    except SystemRole.DoesNotExist:
        messages.error(request, "Rol no encontrado.")
        return redirect("admin-settings-roles")

    # Get existing permissions for this role
    existing_perms = {p.module: p for p in RolePermission.objects.filter(role=role)}

    # If no permissions exist, apply defaults based on role code
    if not existing_perms:
        role_code = role.base_role or role.code
        defaults = DEFAULT_ROLE_PERMISSIONS.get(role_code, {})
        for module_code, flags in defaults.items():
            RolePermission.objects.create(
                role=role,
                module=module_code,
                can_create="C" in flags,
                can_edit="E" in flags,
                can_delete="D" in flags,
                can_view="V" in flags,
            )
        # Refresh permissions
        existing_perms = {p.module: p for p in RolePermission.objects.filter(role=role)}

    # Build permission structure by category
    categories_data = {}
    for category_code, category_name in PermissionCategory.choices:
        # Skip SISTEMA category for non-superusers
        if category_code == "SISTEMA" and not request.user.is_superuser:
            continue

        modules = []
        for module_code, module_name in PermissionModule.choices:
            if MODULE_CATEGORIES.get(module_code) == category_code:
                is_superuser_only = module_code in SUPERUSER_ONLY_MODULES
                # Non-superusers can see modules but can't modify superuser-only ones
                perm = existing_perms.get(module_code)
                modules.append({
                    "code": module_code,
                    "name": module_name,
                    "description": MODULE_DESCRIPTIONS.get(module_code, ""),
                    "can_create": perm.can_create if perm else False,
                    "can_edit": perm.can_edit if perm else False,
                    "can_delete": perm.can_delete if perm else False,
                    "can_view": perm.can_view if perm else False,
                    "allow_all": perm.allow_all if perm else False,
                    "superuser_only": is_superuser_only,
                    "disabled": is_superuser_only and not request.user.is_superuser,
                })

        if modules:
            categories_data[category_code] = {
                "name": category_name,
                "modules": modules,
            }

    # Department-specific permissions
    departments = Department.objects.filter(is_active=True).order_by("name")
    role_code = role.base_role or role.code

    # Get existing department permissions for this role code
    existing_dept_perms = {}
    for perm in DepartmentRolePermission.objects.filter(role_code=role_code):
        key = (perm.department_id, perm.permission_code)
        existing_dept_perms[key] = perm.is_allowed

    # Build department permissions structure
    dept_permissions_data = []
    for dept in departments:
        perms = []
        for perm_code, perm_name in DepartmentPermissionCode.choices:
            key = (dept.id, perm_code)
            perms.append({
                "code": perm_code,
                "name": perm_name,
                "is_allowed": existing_dept_perms.get(key, False),
            })
        dept_permissions_data.append({
            "id": dept.id,
            "name": dept.name,
            "code": dept.code,
            "permissions": perms,
        })

    context = {
        "title": f"Permisos - {role.name}",
        "role": role,
        "categories": categories_data,
        "is_superuser": request.user.is_superuser,
        "active_nav": "config_roles",
        "departments": dept_permissions_data,
        "dept_permission_codes": list(DepartmentPermissionCode.choices),
    }
    return render(request, "admin/settings/role_permissions.html", context)


# =============================================================================
# Appointments Views
# =============================================================================

def update_late_appointments():
    """
    Mark confirmed appointments as LATE if:
    - 10+ minutes have passed since the scheduled start time
    - Patient hasn't checked in yet
    - Doctor is NOT currently with another patient (so it's the patient's fault)
    """
    from appointments.models import Appointment, AppointmentStatus
    from datetime import timedelta

    now = timezone.now()
    ten_minutes_ago = now - timedelta(minutes=10)
    today = now.date()

    # Find confirmed appointments that started more than 10 minutes ago
    late_candidates = Appointment.objects.filter(
        status=AppointmentStatus.CONFIRMED,
        start_at__date=today,
        start_at__lte=ten_minutes_ago
    )

    for appointment in late_candidates:
        # Check if doctor is currently busy with another patient (IN_PROGRESS appointment)
        doctor_busy = Appointment.objects.filter(
            doctor=appointment.doctor,
            status=AppointmentStatus.IN_PROGRESS,
            start_at__date=today
        ).exists()

        # Only mark as late if doctor is NOT busy (meaning it's the patient who is late)
        if not doctor_busy:
            appointment.status = AppointmentStatus.LATE
            appointment.save(update_fields=['status'])


@login_required(login_url="/")
def admin_citas(request):
    """Admin view for appointments management."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from appointments.models import Appointment, AppointmentStatus
    from staff.models import Doctor

    # Update late appointments before showing the list
    update_late_appointments()

    # Get filter parameters
    status_filter = request.GET.get('status', 'all')
    today = timezone.now().date()

    # Base queryset
    appointments = Appointment.objects.select_related('patient', 'doctor__user').order_by('-start_at')

    # Apply filters
    if status_filter == 'upcoming':
        appointments = appointments.filter(start_at__gte=timezone.now(), status__in=[AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
    elif status_filter == 'today':
        appointments = appointments.filter(start_at__date=today)
    elif status_filter == 'completed':
        appointments = appointments.filter(status=AppointmentStatus.ATTENDED)
    elif status_filter == 'cancelled':
        appointments = appointments.filter(status=AppointmentStatus.CANCELLED)

    # Statistics
    total_appointments = Appointment.objects.count()
    today_appointments = Appointment.objects.filter(start_at__date=today).count()
    pending_appointments = Appointment.objects.filter(status=AppointmentStatus.PENDING).count()
    confirmed_appointments = Appointment.objects.filter(status=AppointmentStatus.CONFIRMED).count()
    late_appointments = Appointment.objects.filter(status=AppointmentStatus.LATE).count()
    in_progress_appointments = Appointment.objects.filter(status=AppointmentStatus.IN_PROGRESS).count()

    # Get doctors for filter
    doctors = Doctor.objects.select_related('user').filter(is_active=True)

    context = {
        "title": "Citas",
        "active_nav": "citas",
        "appointments": appointments[:100],
        "total_appointments": total_appointments,
        "today_appointments": today_appointments,
        "pending_appointments": pending_appointments,
        "confirmed_appointments": confirmed_appointments,
        "late_appointments": late_appointments,
        "in_progress_appointments": in_progress_appointments,
        "doctors": doctors,
        "current_filter": status_filter,
        "statuses": AppointmentStatus.choices,
    }
    return render(request, "admin/citas/index.html", context)


@login_required(login_url="/")
def admin_citas_nueva(request):
    """Admin view for creating a new appointment."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from staff.models import Doctor
    from patients.models import Patient
    from departments.models import Department
    from ui.models import GeneralSettings

    doctors = Doctor.objects.select_related('user', 'job_position__department').filter(is_active=True)
    departments = Department.objects.filter(is_active=True).order_by('name')
    patients = Patient.objects.all().order_by('first_name', 'last_name')[:500]
    hospital_settings = GeneralSettings.load()

    # Appointment types
    appointment_types = [
        ('checkup', 'Check-up'),
        ('consultation', 'Consulta'),
        ('followup', 'Seguimiento'),
        ('emergency', 'Emergencia'),
        ('procedure', 'Procedimiento'),
    ]

    # Duration options
    durations = [
        (15, '15 minutos'),
        (30, '30 minutos'),
        (45, '45 minutos'),
        (60, '60 minutos'),
        (90, '90 minutos'),
    ]

    # Time slots based on hospital settings
    open_hour = hospital_settings.appointments_open_hour or 8
    close_hour = hospital_settings.appointments_close_hour or 18
    time_slots = []
    for hour in range(open_hour, close_hour + 1):
        for minute in [0, 30]:
            # Don't add 30 min slot for the closing hour
            if hour == close_hour and minute == 30:
                continue
            time_slots.append(f"{hour:02d}:{minute:02d}")

    context = {
        "title": "Nueva Cita",
        "active_nav": "citas",
        "doctors": doctors,
        "departments": departments,
        "patients": patients,
        "appointment_types": appointment_types,
        "durations": durations,
        "time_slots": time_slots,
    }
    return render(request, "admin/citas/nueva.html", context)


@login_required(login_url="/")
def admin_citas_calendario(request):
    """Admin view for calendar view of appointments."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from appointments.models import Appointment, AppointmentStatus
    from staff.models import Doctor
    from ui.models import GeneralSettings

    doctors = Doctor.objects.select_related('user').filter(is_active=True)
    hospital_settings = GeneralSettings.load()

    context = {
        "title": "Calendario de Citas",
        "active_nav": "citas",
        "doctors": doctors,
        "statuses": AppointmentStatus.choices,
        "hospital_settings": hospital_settings,
    }
    return render(request, "admin/citas/calendario.html", context)


@login_required(login_url="/")
def admin_citas_solicitudes(request):
    """Admin view for appointment requests."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from appointments.models import AppointmentRequest, AppointmentRequestStatus
    from ui.models import GeneralSettings

    hospital_settings = GeneralSettings.load()

    # Get filter from query params
    status_filter = request.GET.get('status', 'pending')

    pending = AppointmentRequest.objects.filter(
        status=AppointmentRequestStatus.PENDING
    ).select_related('patient', 'preferred_doctor__user').order_by('-created_at')

    approved = AppointmentRequest.objects.filter(
        status=AppointmentRequestStatus.APPROVED
    ).select_related('patient', 'preferred_doctor__user', 'reviewed_by').order_by('-reviewed_at')[:50]

    rejected = AppointmentRequest.objects.filter(
        status=AppointmentRequestStatus.REJECTED
    ).select_related('patient', 'preferred_doctor__user', 'reviewed_by').order_by('-reviewed_at')[:50]

    # Determine which requests to show based on filter
    if status_filter == 'approved':
        requests = approved
    elif status_filter == 'rejected':
        requests = rejected
    else:
        requests = pending

    context = {
        "title": "Solicitudes de Citas",
        "active_nav": "citas",
        "requests": requests,
        "pending_requests": pending,
        "approved_requests": approved,
        "rejected_requests": rejected,
        "pending_count": pending.count(),
        "approved_count": approved.count(),
        "rejected_count": rejected.count(),
        "status_filter": status_filter,
        "hospital_settings": hospital_settings,
    }
    return render(request, "admin/citas/solicitudes.html", context)


@login_required(login_url="/")
def admin_examenes(request):
    """Admin view for lab orders and exams management."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import MedicalExam, ExamCategory, LabOrder, LabOrderStatus, ResultFlag, SampleType
    from django.db.models import Avg, Count, Q
    from django.utils import timezone
    from datetime import timedelta

    # Get all exams (catalog)
    exams = MedicalExam.objects.filter(is_active=True).order_by('category', 'name')
    lab_exams = [e for e in exams if e.category == 'LABORATORIO']
    imaging_exams = [e for e in exams if e.category == 'IMAGENES']
    funcion_organica_exams = [e for e in exams if e.category == 'FUNCION_ORGANICA']

    # Get lab orders
    lab_orders = LabOrder.objects.filter(is_active=True).select_related(
        'patient', 'exam', 'created_by', 'collected_by', 'reported_by'
    ).order_by('-ordered_at')

    # Statistics
    total_orders = lab_orders.count()
    pending_orders = lab_orders.filter(status__in=[LabOrderStatus.PENDING, LabOrderStatus.IN_PROGRESS]).count()
    completed_today = lab_orders.filter(
        status=LabOrderStatus.REPORTED,
        reported_at__date=timezone.now().date()
    ).count()

    # Abnormal results count
    abnormal_count = LabOrder.objects.filter(
        is_active=True,
        results__flag__in=[ResultFlag.ABNORMAL, ResultFlag.CRITICAL]
    ).distinct().count()

    # Average turnaround time (for reported orders)
    reported_orders = lab_orders.filter(status=LabOrderStatus.REPORTED, reported_at__isnull=False)
    avg_tat = None
    if reported_orders.exists():
        total_tat = 0
        count = 0
        for order in reported_orders[:50]:  # Last 50 orders for performance
            if order.turnaround_time:
                total_tat += order.turnaround_time
                count += 1
        if count > 0:
            avg_tat = round(total_tat / count, 1)

    # Critical results
    critical_orders = LabOrder.objects.filter(
        is_active=True,
        results__flag=ResultFlag.CRITICAL
    ).select_related('patient', 'exam').distinct()[:5]

    # Get patients for new order modal
    from patients.models import Patient
    patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')[:100]

    # Get doctors for new order modal
    from staff.models import Doctor
    doctors = Doctor.objects.filter(is_active=True).select_related('job_position__department').order_by('first_name', 'last_name')

    # Get unique departments for filter
    from departments.models import Department
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Hospital settings for lab schedule hours
    from ui.models import GeneralSettings
    settings = GeneralSettings.load()
    open_hour = settings.lab_open_hour
    close_hour = settings.lab_close_hour

    # Generate time slots based on lab hours (include closing hour)
    time_slots = []
    for hour in range(open_hour, close_hour + 1):
        time_slots.append({
            'hour': hour,
            'label': f"{hour:02d}:00",
            'orders': []
        })

    # Today's scheduled orders for calendar
    today = timezone.now().date()
    scheduled_orders = LabOrder.objects.filter(
        is_active=True,
        scheduled_at__date=today,
        status__in=[LabOrderStatus.PENDING, LabOrderStatus.IN_PROGRESS]
    ).select_related('patient', 'exam').order_by('scheduled_at')

    # Group orders by scheduled hour
    for order in scheduled_orders:
        order_hour = order.scheduled_at.hour
        for slot in time_slots:
            if slot['hour'] == order_hour:
                slot['orders'].append(order)
                break

    # Upcoming exams (ONLY scheduled orders - exams with appointments)
    from django.db.models import Case, When, IntegerField
    upcoming_orders = LabOrder.objects.filter(
        is_active=True,
        status__in=[LabOrderStatus.PENDING, LabOrderStatus.IN_PROGRESS],
        scheduled_at__isnull=False  # Only show scheduled exams
    ).exclude(
        expires_at__lt=today  # Exclude expired orders
    ).select_related('patient', 'exam').annotate(
        priority_order=Case(
            When(priority='STAT', then=0),
            When(priority='URGENT', then=1),
            default=2,
            output_field=IntegerField()
        )
    ).order_by('scheduled_at', 'priority_order')[:15]

    context = {
        "title": "Laboratorio",
        "active_nav": "examenes",
        # Lab orders
        "lab_orders": lab_orders[:50],
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "completed_today": completed_today,
        "abnormal_count": abnormal_count,
        "avg_tat": avg_tat,
        "critical_orders": critical_orders,
        # Exam catalog
        "exams": exams,
        "lab_exams": lab_exams,
        "imaging_exams": imaging_exams,
        "funcion_organica_exams": funcion_organica_exams,
        "exam_categories": ExamCategory.choices,
        "sample_types": SampleType.choices,
        "order_statuses": LabOrderStatus.choices,
        # For new order
        "patients": patients,
        "doctors": doctors,
        "departments": departments,
        # Schedule
        "settings": settings,
        "time_slots": time_slots,
        "upcoming_orders": upcoming_orders,
    }
    return render(request, "admin/examenes/index.html", context)


@login_required(login_url="/")
def admin_emergencias(request):
    """Admin view for emergencies - shows ALL emergency visits from all departments."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from emergencies.models import EmergencyVisit, EmergencyVisitStatus
    from departments.models import Department, DepartmentCareModel
    from django.db.models import Count, Q
    from django.utils import timezone

    # Get all active emergency visits
    visits = EmergencyVisit.objects.exclude(
        status__in=[EmergencyVisitStatus.DISCHARGED, EmergencyVisitStatus.REFERRED]
    ).select_related(
        'patient', 'department', 'attending_doctor', 'attending_doctor__user'
    ).order_by('-arrival_at')

    # Stats by status
    stats = {
        'registered': visits.filter(status=EmergencyVisitStatus.REGISTERED).count(),
        'waiting': visits.filter(status=EmergencyVisitStatus.WAITING).count(),
        'in_consultation': visits.filter(status=EmergencyVisitStatus.IN_CONSULTATION).count(),
        'pending_pharmacy': visits.filter(status=EmergencyVisitStatus.PENDING_PHARMACY).count(),
        'total': visits.count(),
    }

    # Get emergency departments for filter
    emergency_departments = Department.objects.filter(
        is_active=True,
        care_model=DepartmentCareModel.ACUTE_CARE
    ).order_by('name')

    context = {
        'visits': visits,
        'stats': stats,
        'departments': emergency_departments,
        'statuses': EmergencyVisitStatus.choices,
        'active_nav': 'emergencias',
        'title': 'Emergencias',
    }
    return render(request, "admin/emergencias/index.html", context)


@login_required(login_url="/")
def admin_farmacia(request):
    """Admin view for pharmacy management."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import PharmacyProduct, MedicationCategory, Unit
    from datetime import timedelta

    products = list(PharmacyProduct.objects.filter(is_active=True).order_by('category', 'name'))

    # Calculate statistics
    total_products = len(products)
    out_of_stock_count = sum(1 for p in products if p.stock == 0)
    low_stock_count = sum(1 for p in products if p.is_low_stock and p.stock > 0)
    total_value = sum(p.price * p.stock for p in products)

    # Products expiring in next 30 days (exclude out of stock)
    from datetime import date
    today = date.today()
    thirty_days = today + timedelta(days=30)
    expiring_soon = sum(1 for p in products if p.stock > 0 and p.expiry_date and today <= p.expiry_date <= thirty_days)

    # Products added this month
    month_start = today.replace(day=1)
    new_this_month = PharmacyProduct.objects.filter(
        is_active=True,
        created_at__date__gte=month_start
    ).count()

    # Group by category
    categories = []
    for cat_value, cat_label in MedicationCategory.choices:
        cat_products = [p for p in products if p.category == cat_value]
        if cat_products:
            categories.append({
                'value': cat_value,
                'label': cat_label,
                'count': len(cat_products),
            })

    units = Unit.objects.filter(is_active=True).order_by('name')

    context = {
        "title": "Farmacia",
        "active_nav": "pharmacy",
        "products": products,
        "total_products": total_products,
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "total_value": total_value,
        "expiring_soon": expiring_soon,
        "new_this_month": new_this_month,
        "categories": categories,
        "medication_categories": MedicationCategory.choices,
        "units": units,
    }
    return render(request, "admin/farmacia/index.html", context)


@login_required(login_url="/")
def admin_farmacia_detail(request, product_id):
    """Admin view for pharmacy product detail with transaction history."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import PharmacyProduct, PharmacyTransaction, MedicationCategory, Unit

    try:
        product = PharmacyProduct.objects.get(id=product_id, is_active=True)
    except PharmacyProduct.DoesNotExist:
        messages.error(request, "Producto no encontrado.")
        return redirect("admin-farmacia")

    # Get transactions for this product
    transactions = PharmacyTransaction.objects.filter(
        product=product
    ).select_related('created_by').order_by('-created_at')

    units = Unit.objects.filter(is_active=True).order_by('name')

    context = {
        "title": product.name,
        "active_nav": "pharmacy",
        "product": product,
        "transactions": transactions,
        "medication_categories": MedicationCategory.choices,
        "units": units,
    }
    return render(request, "admin/farmacia/detail.html", context)


@login_required(login_url="/")
def admin_inventario(request):
    """Admin view for inventory/supplies management."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import InventoryItem, InventoryItemCategory, Unit

    items = list(InventoryItem.objects.filter(is_active=True).select_related('category').order_by('category__name', 'name'))
    categories = InventoryItemCategory.objects.filter(is_active=True).order_by('name')
    units = Unit.objects.filter(is_active=True).order_by('name')

    # Calculate statistics
    total_items = len(items)
    low_stock_count = sum(1 for i in items if i.is_low_stock and i.stock > 0)
    out_of_stock_count = sum(1 for i in items if i.stock == 0)
    total_value = sum(i.price * i.stock for i in items)

    context = {
        "title": "Inventario",
        "active_nav": "inventory",
        "items": items,
        "total_items": total_items,
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "total_value": total_value,
        "categories": categories,
        "units": units,
    }
    return render(request, "admin/inventario/index.html", context)


@login_required(login_url="/")
def admin_inventario_detail(request, item_id):
    """Admin view for inventory item detail with transaction history."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import InventoryItem, InventoryTransaction, InventoryItemCategory, Unit

    try:
        item = InventoryItem.objects.select_related('category').get(id=item_id, is_active=True)
    except InventoryItem.DoesNotExist:
        messages.error(request, "Item no encontrado.")
        return redirect("admin-inventario")

    # Get transactions for this item
    transactions = InventoryTransaction.objects.filter(
        item=item
    ).select_related('created_by').order_by('-created_at')

    categories = InventoryItemCategory.objects.filter(is_active=True).order_by('name')
    units = Unit.objects.filter(is_active=True).order_by('name')

    context = {
        "title": item.name,
        "active_nav": "inventory",
        "item": item,
        "transactions": transactions,
        "categories": categories,
        "units": units,
    }
    return render(request, "admin/inventario/detail.html", context)


@login_required(login_url="/")
def admin_inventario_export_pdf(request, item_id):
    """Export inventory item detail with transaction history as PDF."""
    from django.http import HttpResponse
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from io import BytesIO
    import os

    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta seccion.")

    from ui.models import InventoryItem, InventoryTransaction, GeneralSettings

    try:
        item = InventoryItem.objects.select_related('category').get(id=item_id, is_active=True)
    except InventoryItem.DoesNotExist:
        return HttpResponseForbidden("Item no encontrado.")

    transactions = InventoryTransaction.objects.filter(
        item=item
    ).select_related('created_by').order_by('-created_at')

    settings_obj = GeneralSettings.load()

    # Create PDF
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch)
    elements = []
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=18, spaceAfter=6, textColor=colors.HexColor('#1e293b'))
    subtitle_style = ParagraphStyle('CustomSubtitle', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#64748b'), spaceAfter=20)
    header_style = ParagraphStyle('Header', parent=styles['Heading2'], fontSize=14, spaceAfter=10, spaceBefore=20, textColor=colors.HexColor('#1e293b'))
    normal_style = ParagraphStyle('CustomNormal', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#1e293b'))

    # Header with hospital info
    hospital_name = settings_obj.hospital_name if settings_obj else "Hospital"
    elements.append(Paragraph(hospital_name, title_style))
    elements.append(Paragraph(f"Reporte de Inventario - {item.name}", subtitle_style))

    # Item Information Table
    elements.append(Paragraph("Información del Item", header_style))

    status_text = "Sin Stock" if item.stock == 0 else ("Stock Bajo" if item.is_low_stock else "En Stock")
    category_name = item.category.name if item.category else "-"

    info_data = [
        ["Código:", item.code, "Categoría:", category_name],
        ["Nombre:", item.name, "Estado:", status_text],
        ["Ubicación:", item.location or "-", "Unidad:", item.unit],
        ["Stock Actual:", str(item.stock), "Stock Mínimo:", str(item.min_stock)],
        ["Precio Unitario:", f"${item.price}", "Valor Total:", f"${float(item.price) * item.stock:.2f}"],
    ]

    info_table = Table(info_data, colWidths=[1.5*inch, 2*inch, 1.5*inch, 2*inch])
    info_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f8fafc')),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#f8fafc')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1e293b')),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(info_table)

    # Description
    if item.description:
        elements.append(Paragraph("Descripción", header_style))
        elements.append(Paragraph(item.description, normal_style))

    # Transaction History
    elements.append(Paragraph("Historial de Movimientos", header_style))

    if transactions.exists():
        # Transaction table header
        tx_data = [["Fecha", "Acción", "Cantidad", "Stock Anterior", "Stock Nuevo", "Usuario"]]

        type_labels = {
            'INITIAL': 'Stock Inicial',
            'RECEIVED': 'Recibido',
            'USED': 'Usado',
            'ADJUSTMENT': 'Ajuste',
            'EXPIRED': 'Expirado',
            'RETURNED': 'Devuelto',
        }

        for tx in transactions:
            qty_str = f"+{tx.quantity}" if tx.quantity > 0 else str(tx.quantity)
            user_name = tx.created_by.get_full_name() if tx.created_by else "-"
            if not user_name.strip():
                user_name = tx.created_by.username if tx.created_by else "-"
            type_label = type_labels.get(tx.transaction_type, tx.transaction_type)
            tx_data.append([
                tx.created_at.strftime("%Y-%m-%d %H:%M"),
                type_label,
                qty_str,
                str(tx.previous_stock),
                str(tx.new_stock),
                user_name
            ])

        tx_table = Table(tx_data, colWidths=[1.2*inch, 1*inch, 0.8*inch, 1*inch, 1*inch, 1.5*inch])
        tx_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f1f5f9')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#64748b')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ]))
        elements.append(tx_table)
    else:
        elements.append(Paragraph("No hay historial de movimientos registrado.", normal_style))

    # Footer with generation date
    elements.append(Spacer(1, 30))
    footer_style = ParagraphStyle('Footer', parent=styles['Normal'], fontSize=8, textColor=colors.HexColor('#94a3b8'), alignment=TA_CENTER)
    from datetime import datetime
    elements.append(Paragraph(f"Generado el {datetime.now().strftime('%Y-%m-%d %H:%M')} por {request.user.get_full_name() or request.user.username}", footer_style))

    # Build PDF
    doc.build(elements)
    buffer.seek(0)

    # Create response
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    from datetime import date
    filename = f"inventario_{item.code}_{date.today().strftime('%Y%m%d')}.pdf"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required(login_url="/")
def admin_save_role_permissions(request, role_id):
    """Save permissions for a role."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    if request.method != "POST":
        return redirect("admin_role_permissions", role_id=role_id)

    from users.models import (
        SystemRole, RolePermission, PermissionModule,
        MODULE_CATEGORIES, SUPERUSER_ONLY_MODULES
    )
    from departments.models import Department, DepartmentRolePermission, DepartmentPermissionCode

    try:
        role = SystemRole.objects.get(id=role_id)
    except SystemRole.DoesNotExist:
        messages.error(request, "Rol no encontrado.")
        return redirect("admin-settings-roles")

    role_code = role.base_role or role.code

    # Process each module permission
    for module_code, _ in PermissionModule.choices:
        # Skip SISTEMA modules for non-superusers
        if MODULE_CATEGORIES.get(module_code) == "SISTEMA" and not request.user.is_superuser:
            continue
        # Skip superuser-only modules for non-superusers
        if module_code in SUPERUSER_ONLY_MODULES and not request.user.is_superuser:
            continue

        can_create = request.POST.get(f"{module_code}_create") == "on"
        can_edit = request.POST.get(f"{module_code}_edit") == "on"
        can_delete = request.POST.get(f"{module_code}_delete") == "on"
        can_view = request.POST.get(f"{module_code}_view") == "on"

        # Update or create permission
        perm, created = RolePermission.objects.update_or_create(
            role=role,
            module=module_code,
            defaults={
                "can_create": can_create,
                "can_edit": can_edit,
                "can_delete": can_delete,
                "can_view": can_view,
            }
        )

    # Process department permissions
    departments = Department.objects.filter(is_active=True)
    for dept in departments:
        for perm_code, _ in DepartmentPermissionCode.choices:
            field_name = f"dept_{dept.id}_{perm_code}"
            is_allowed = request.POST.get(field_name) == "on"

            if is_allowed:
                # Create or update permission as allowed
                DepartmentRolePermission.objects.update_or_create(
                    department=dept,
                    role_code=role_code,
                    permission_code=perm_code,
                    defaults={
                        "is_allowed": True,
                        "created_by": request.user,
                    }
                )
            else:
                # Delete permission if exists (or set to not allowed)
                DepartmentRolePermission.objects.filter(
                    department=dept,
                    role_code=role_code,
                    permission_code=perm_code,
                ).delete()

    messages.success(request, f"Permisos del rol '{role.name}' guardados exitosamente.")
    return redirect("admin_role_permissions", role_id=role_id)


# =============================================================================
# BILLING VIEWS
# =============================================================================

@login_required(login_url="/")
def admin_billing_panel(request):
    """Billing dashboard with key metrics."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from billing.models import Invoice, InvoiceStatus
    from django.db.models import Sum
    from datetime import date

    today = date.today()
    month_start = today.replace(day=1)

    # Stats
    stats = {
        "facturado_mes": Invoice.objects.filter(
            created_at__date__gte=month_start
        ).aggregate(total=Sum("amount"))["total"] or 0,
        "cobrado_mes": Invoice.objects.filter(
            status=InvoiceStatus.PAID,
            created_at__date__gte=month_start
        ).aggregate(total=Sum("amount"))["total"] or 0,
        "pendiente": Invoice.objects.filter(
            status=InvoiceStatus.ISSUED
        ).aggregate(total=Sum("amount"))["total"] or 0,
        "facturas_pendientes": Invoice.objects.filter(status=InvoiceStatus.ISSUED).count(),
        "facturas_hoy": Invoice.objects.filter(created_at__date=today).count(),
        "total_hoy": Invoice.objects.filter(
            created_at__date=today
        ).aggregate(total=Sum("amount"))["total"] or 0,
    }

    # Recent invoices
    recent_invoices = Invoice.objects.select_related(
        "patient", "department"
    ).order_by("-created_at")[:10]

    # Payments by method — real data from paid invoices this month
    from billing.models import Invoice as _Inv
    paid_qs = _Inv.objects.filter(status=InvoiceStatus.PAID, created_at__date__gte=month_start)
    def _method_stats(method):
        qs = paid_qs.filter(payment_method=method)
        return {
            'total': qs.aggregate(t=Sum('amount'))['t'] or 0,
            'count': qs.count(),
        }
    _cash = _method_stats('CASH')
    _card = _method_stats('CARD')
    _transfer = _method_stats('TRANSFER')
    _insurance = _method_stats('INSURANCE')
    payments_by_method = {
        "cash": _cash['total'], "cash_count": _cash['count'],
        "card": _card['total'], "card_count": _card['count'],
        "transfer": _transfer['total'], "transfer_count": _transfer['count'],
        "insurance": _insurance['total'], "insurance_count": _insurance['count'],
    }

    context = {
        "title": "Panel de Facturación",
        "stats": stats,
        "recent_invoices": recent_invoices,
        "payments_by_method": payments_by_method,
    }
    return render(request, "admin/billing/panel.html", context)


@login_required(login_url="/")
def admin_billing_invoices(request):
    """List and manage invoices."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from billing.models import Invoice, InvoiceStatus

    # Filters
    status_filter = request.GET.get("status", "")
    department_filter = request.GET.get("department", "")
    search = request.GET.get("q", "")
    date_from = request.GET.get("date_from", "")
    date_to = request.GET.get("date_to", "")

    invoices = Invoice.objects.select_related("patient", "department").order_by("-created_at")

    if status_filter:
        invoices = invoices.filter(status=status_filter)
    if department_filter:
        invoices = invoices.filter(department_id=department_filter)
    if search:
        invoices = invoices.filter(
            Q(invoice_number__icontains=search) |
            Q(patient__first_name__icontains=search) |
            Q(patient__last_name__icontains=search)
        )
    if date_from:
        invoices = invoices.filter(created_at__date__gte=date_from)
    if date_to:
        invoices = invoices.filter(created_at__date__lte=date_to)

    # Counts
    counts = {
        "total": Invoice.objects.count(),
        "paid": Invoice.objects.filter(status=InvoiceStatus.PAID).count(),
        "issued": Invoice.objects.filter(status=InvoiceStatus.ISSUED).count(),
        "draft": Invoice.objects.filter(status=InvoiceStatus.DRAFT).count(),
    }

    # Pagination
    page = int(request.GET.get("page", 1))
    per_page = 20
    total_count = invoices.count()
    invoices = invoices[(page - 1) * per_page:page * per_page]

    departments = Department.objects.filter(is_active=True).order_by("name")

    context = {
        "title": "Facturas",
        "invoices": invoices,
        "counts": counts,
        "departments": departments,
        "total_count": total_count,
        "current_page": page,
        "has_previous": page > 1,
        "has_next": page * per_page < total_count,
    }
    return render(request, "admin/billing/invoices.html", context)


@login_required(login_url="/")
def admin_billing_payments(request):
    """Manage payments."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from billing.models import Invoice, InvoiceStatus
    from django.db.models import Sum
    from datetime import timedelta, date

    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    # Stats
    paid_today = Invoice.objects.filter(status=InvoiceStatus.PAID, updated_at__date=today)
    paid_week = Invoice.objects.filter(status=InvoiceStatus.PAID, updated_at__date__gte=week_start)
    paid_month = Invoice.objects.filter(status=InvoiceStatus.PAID, updated_at__date__gte=month_start)
    pending = Invoice.objects.filter(status=InvoiceStatus.ISSUED)

    stats = {
        "today": paid_today.aggregate(total=Sum("amount"))["total"] or 0,
        "today_count": paid_today.count(),
        "week": paid_week.aggregate(total=Sum("amount"))["total"] or 0,
        "week_count": paid_week.count(),
        "month": paid_month.aggregate(total=Sum("amount"))["total"] or 0,
        "month_count": paid_month.count(),
        "pending": pending.aggregate(total=Sum("amount"))["total"] or 0,
        "pending_count": pending.count(),
    }

    # Recent payments
    payments = []
    for inv in Invoice.objects.filter(status=InvoiceStatus.PAID).select_related("patient").order_by("-updated_at")[:50]:
        payments.append({
            "invoice": inv,
            "paid_at": inv.updated_at,
            "amount": inv.amount,
            "method": "cash",
            "reference": "",
        })

    context = {
        "title": "Cobros",
        "stats": stats,
        "payments": payments,
    }
    return render(request, "admin/billing/payments.html", context)


@login_required(login_url="/")
def admin_billing_insurers(request):
    """Manage insurance providers."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from billing.models import Insurer, Invoice
    from django.db.models import Sum
    from django.utils import timezone

    # Obtener todas las aseguradoras
    insurers_qs = Insurer.objects.all()

    # Calcular estadísticas
    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # Preparar datos de aseguradoras con estadísticas
    insurers = []
    for insurer in insurers_qs:
        # Contar facturas del mes y total facturado
        month_invoices = Invoice.objects.filter(
            insurer=insurer,
            created_at__gte=month_start
        )
        total_invoices = Invoice.objects.filter(insurer=insurer)

        month_billed = month_invoices.aggregate(total=Sum('amount'))['total'] or 0
        total_billed = total_invoices.aggregate(total=Sum('amount'))['total'] or 0
        invoice_count = total_invoices.count()

        insurers.append({
            'id': insurer.id,
            'name': insurer.name,
            'code': insurer.code,
            'ruc': insurer.ruc,
            'coverage_percentage': float(insurer.coverage_percentage),
            'patient_copay': insurer.patient_copay_percentage,
            'payment_days': insurer.payment_days,
            'contact_name': insurer.contact_name,
            'contact_phone': insurer.contact_phone,
            'contact_email': insurer.contact_email,
            'address': insurer.address,
            'notes': insurer.notes,
            'logo_url': insurer.logo.url if insurer.logo else None,
            'is_active': insurer.is_active,
            'patients_count': 0,  # TODO: contar pacientes con esta aseguradora
            'invoices_month': month_invoices.count(),
            'billed_month': float(month_billed),
        })

    # Estadísticas generales
    total_month_billed = Invoice.objects.filter(
        insurer__isnull=False,
        created_at__gte=month_start
    ).aggregate(total=Sum('amount'))['total'] or 0

    stats = {
        "total": insurers_qs.count(),
        "active": insurers_qs.filter(is_active=True).count(),
        "billed_month": float(total_month_billed),
    }

    context = {
        "title": "Aseguradoras",
        "insurers": insurers,
        "stats": stats,
    }
    return render(request, "admin/billing/insurers.html", context)


@login_required(login_url="/")
def admin_billing_services(request):
    """Manage service charges and pricing."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from ui.models import ServiceCharge, BillingSettings

    billing_settings = BillingSettings.load()
    services_qs = ServiceCharge.objects.all().order_by("category", "name")

    services = []
    for svc in services_qs:
        services.append({
            "id": svc.id,
            "name": svc.name,
            "code": svc.code,
            "category": svc.category,
            "base_amount": svc.base_amount,
            "is_active": svc.is_active,
            "price_level_1": round(float(svc.base_amount) * float(billing_settings.level_1_multiplier), 2),
            "price_level_4": round(float(svc.base_amount) * float(billing_settings.level_4_multiplier), 2),
        })

    context = {
        "title": "Servicios y Tarifas",
        "services": services,
        "billing_settings": billing_settings,
    }
    return render(request, "admin/billing/services.html", context)


@login_required(login_url="/")
def admin_billing_charges(request):
    """Manage charges on invoices."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from billing.models import Charge, Invoice, InvoiceStatus
    from ui.models import ServiceCharge, MedicalExam, PharmacyProduct
    from patients.models import Patient
    from django.db.models import Sum

    # Get charges with related data (including exam and pharmacy_product)
    charges_qs = Charge.objects.select_related(
        'invoice', 'service', 'exam', 'pharmacy_product', 'patient', 'created_by'
    ).order_by('-created_at')

    # Filters
    status_filter = request.GET.get('status', '')
    patient_filter = request.GET.get('patient', '')
    charge_type_filter = request.GET.get('type', '')
    search = request.GET.get('q', '')

    if status_filter:
        charges_qs = charges_qs.filter(invoice__status=status_filter)
    if patient_filter:
        charges_qs = charges_qs.filter(patient_id=patient_filter)
    if charge_type_filter:
        charges_qs = charges_qs.filter(charge_type=charge_type_filter)
    if search:
        charges_qs = charges_qs.filter(
            Q(service__name__icontains=search) |
            Q(exam__name__icontains=search) |
            Q(pharmacy_product__name__icontains=search) |
            Q(patient__first_name__icontains=search) |
            Q(patient__last_name__icontains=search) |
            Q(invoice__invoice_number__icontains=search) |
            Q(description__icontains=search)
        )

    # Counts
    from datetime import date
    today = date.today()
    counts = {
        'total': Charge.objects.count(),
        'today': Charge.objects.filter(created_at__date=today).count(),
        'open_invoices': Invoice.objects.filter(status=InvoiceStatus.DRAFT).count(),
        'today_amount': Charge.objects.filter(created_at__date=today).aggregate(
            total=Sum('subtotal'))['total'] or 0,
    }

    # Get services, exams, pharmacy products and patients for the modal
    services = ServiceCharge.objects.filter(is_active=True).order_by('category', 'name')
    exams = MedicalExam.objects.filter(is_active=True).order_by('category', 'name')
    pharmacy_products = PharmacyProduct.objects.filter(is_active=True).order_by('category', 'name')
    patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')[:100]

    context = {
        'title': 'Cobros',
        'charges': charges_qs[:100],
        'counts': counts,
        'services': services,
        'exams': exams,
        'pharmacy_products': pharmacy_products,
        'patients': patients,
    }
    return render(request, 'admin/billing/charges.html', context)


@login_required(login_url="/")
def admin_billing_reports(request):
    """Billing reports and analytics."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from billing.models import Invoice, InvoiceStatus
    from django.db.models import Sum
    from datetime import date

    today = date.today()
    month_start = today.replace(day=1)

    report = {
        "total_facturado": Invoice.objects.filter(
            created_at__date__gte=month_start
        ).aggregate(total=Sum("amount"))["total"] or 0,
        "total_cobrado": Invoice.objects.filter(
            status=InvoiceStatus.PAID,
            created_at__date__gte=month_start
        ).aggregate(total=Sum("amount"))["total"] or 0,
        "pendiente": Invoice.objects.filter(
            status=InvoiceStatus.ISSUED
        ).aggregate(total=Sum("amount"))["total"] or 0,
        "facturas_pendientes": Invoice.objects.filter(status=InvoiceStatus.ISSUED).count(),
        "total_facturas": Invoice.objects.filter(created_at__date__gte=month_start).count(),
        "facturas_pagadas": Invoice.objects.filter(
            status=InvoiceStatus.PAID,
            created_at__date__gte=month_start
        ).count(),
        "facturado_change": 12,
        "cobrado_change": 8,
        "total_pagos": Invoice.objects.filter(status=InvoiceStatus.PAID).count(),
    }

    departments = Department.objects.filter(is_active=True).order_by("name")

    context = {
        "title": "Reportes de Facturación",
        "report": report,
        "departments": departments,
        "monthly_data": [],
        "department_revenue": [],
        "top_services": [],
    }
    return render(request, "admin/billing/reports.html", context)


@login_required(login_url="/")
def admin_billing_invoice_detail(request, invoice_id):
    """Invoice detail view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from billing.models import Invoice
    from ui.models import ServiceCharge

    invoice = get_object_or_404(Invoice.objects.select_related(
        'patient', 'department', 'insurer', 'issued_by'
    ).prefetch_related('charges__service', 'charges__exam', 'charges__pharmacy_product'), id=invoice_id)

    services = ServiceCharge.objects.filter(is_active=True).order_by('category', 'name')

    context = {
        "title": f"Factura {invoice.invoice_number}",
        "invoice": invoice,
        "services": services,
    }
    return render(request, "admin/billing/invoice_detail.html", context)


@login_required(login_url="/")
def admin_billing_invoice_print(request, invoice_id):
    """Printable invoice view."""

    from billing.models import Invoice
    from ui.models import GeneralSettings

    invoice = get_object_or_404(Invoice.objects.select_related(
        'patient', 'department', 'insurer', 'issued_by'
    ).prefetch_related('charges__service', 'charges__exam', 'charges__pharmacy_product'), id=invoice_id)

    settings = GeneralSettings.objects.first()

    context = {
        "invoice": invoice,
        "hospital_settings": settings,
    }
    return render(request, "admin/billing/invoice_print.html", context)



# ============================================================================
# ROOMS - Habitaciones
# ============================================================================

@login_required(login_url="/")
def admin_rooms_allotments(request):
    """List room allotments."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from rooms.models import Room, RoomAllotment, RoomStatus, AllotmentStatus
    from surgery.models import Surgery, SurgeryStatus
    from django.db.models import Sum

    # Only active allotments — a discharged patient no longer occupies a bed
    allotments = RoomAllotment.objects.select_related(
        'room', 'patient', 'department', 'attending_doctor__user'
    ).filter(status=AllotmentStatus.ACTIVE).order_by('-allotment_date')

    # Check which patients are in surgery/recovery
    surgery_states = [
        SurgeryStatus.IN_PREOP, SurgeryStatus.IN_TRANSFER, SurgeryStatus.IN_OR,
        SurgeryStatus.IN_URPA, SurgeryStatus.PREOP, SurgeryStatus.RECOVERY
    ]
    patients_in_surgery = set(
        Surgery.objects.filter(status__in=surgery_states).values_list('patient_id', flat=True)
    )

    # Add location status to each allotment (surgery or other location)
    from patients.models import PatientLocation
    for allotment in allotments:
        allotment.patient_away = False
        allotment.away_location = None

        if allotment.patient_id in patients_in_surgery:
            surgery = Surgery.objects.filter(
                patient_id=allotment.patient_id,
                status__in=surgery_states
            ).first()
            if surgery:
                allotment.in_surgery = True
                allotment.patient_away = True
                status_locations = {
                    SurgeryStatus.IN_PREOP: 'Preop',
                    SurgeryStatus.PREOP: 'Preop',
                    SurgeryStatus.IN_TRANSFER: 'Traslado',
                    SurgeryStatus.IN_OR: 'Quirofano',
                    SurgeryStatus.IN_URPA: 'URPA',
                    SurgeryStatus.RECOVERY: 'URPA',
                }
                allotment.surgery_location = status_locations.get(surgery.status, 'Cirugia')
                allotment.away_location = allotment.surgery_location
        else:
            allotment.in_surgery = False
            # Check patient's current_location field
            if allotment.patient.current_location and allotment.patient.current_location != PatientLocation.ROOM:
                allotment.patient_away = True
                location_short = {
                    PatientLocation.LAB: 'Lab',
                    PatientLocation.IMAGING: 'Imagenes',
                    PatientLocation.THERAPY: 'Terapia',
                    PatientLocation.CONSULTATION: 'Consulta',
                    PatientLocation.EMERGENCY: 'Emergencias',
                    PatientLocation.OTHER: 'Fuera',
                }
                allotment.away_location = location_short.get(allotment.patient.current_location, 'Fuera')

    # Stats
    total_rooms = Room.objects.filter(is_active=True).count()
    active_allotments = RoomAllotment.objects.filter(status=AllotmentStatus.ACTIVE).count()
    beds_data = Room.objects.filter(is_active=True).aggregate(
        total=Sum('capacity'),
        occupied=Sum('occupied_beds')
    )
    total_beds = beds_data['total'] or 0
    occupied_beds = beds_data['occupied'] or 0
    available_beds = total_beds - occupied_beds
    occupancy_rate = round((occupied_beds / total_beds * 100), 1) if total_beds > 0 else 0

    stats = {
        'total_rooms': total_rooms,
        'occupied_beds': occupied_beds,
        'available_beds': available_beds,
        'occupancy_rate': occupancy_rate,
    }

    # Get departments for filter dropdown
    from departments.models import Department
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get all rooms for the rooms tab
    rooms = Room.objects.filter(is_active=True).select_related('department').order_by('room_number')

    context = {
        'title': 'Asignaciones de Habitación',
        'allotments': allotments,
        'stats': stats,
        'departments': departments,
        'rooms': rooms,
    }
    return render(request, "admin/rooms/allotments.html", context)


@login_required(login_url="/")
def admin_rooms_new_allotment(request):
    """Form to create new room allotment."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from rooms.models import Room, RoomStatus
    from patients.models import Patient
    from staff.models import MedicalStaff

    # Get available rooms (with available beds)
    rooms = Room.objects.select_related('department').filter(
        is_active=True,
        status__in=[RoomStatus.AVAILABLE, RoomStatus.RESERVED]
    ).order_by('floor', 'room_number')

    # Filter to only rooms with available beds
    rooms = [r for r in rooms if r.available_beds > 0]

    patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')
    doctors = MedicalStaff.objects.select_related('user').filter(
        user__is_active=True
    ).order_by('user__first_name', 'user__last_name')
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get doctors marked as floor doctors
    floor_doctors = MedicalStaff.objects.select_related('user').filter(
        user__is_active=True,
        is_floor_doctor=True
    ).order_by('user__first_name', 'user__last_name')

    context = {
        'title': 'Nueva Asignación',
        'rooms': rooms,
        'patients': patients,
        'doctors': doctors,
        'floor_doctors': floor_doctors,
        'departments': departments,
    }
    return render(request, "admin/rooms/new_allotment.html", context)


@login_required(login_url="/")
def admin_allotment_detail(request, allotment_id):
    """View allotment details."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from rooms.models import RoomAllotment
    from surgery.models import Surgery, SurgeryStatus
    from patients.models import PatientLocation

    allotment = get_object_or_404(
        RoomAllotment.objects.select_related(
            'room', 'room__department', 'patient', 'department',
            'attending_doctor', 'attending_doctor__user', 'created_by'
        ),
        id=allotment_id
    )

    # Check if patient is currently in surgery/recovery
    surgery_states = [
        SurgeryStatus.IN_PREOP, SurgeryStatus.IN_TRANSFER, SurgeryStatus.IN_OR,
        SurgeryStatus.IN_URPA, SurgeryStatus.PREOP, SurgeryStatus.RECOVERY
    ]
    active_surgery = Surgery.objects.filter(
        patient=allotment.patient,
        status__in=surgery_states
    ).select_related('operating_room').first()

    # Determine patient's current location - first check surgery, then patient field
    patient_location = None
    patient_away = False

    if active_surgery:
        patient_away = True
        status_locations = {
            SurgeryStatus.IN_PREOP: 'Sala Preoperatoria',
            SurgeryStatus.PREOP: 'En Preparacion',
            SurgeryStatus.IN_TRANSFER: 'En Traslado a Quirofano',
            SurgeryStatus.IN_OR: f'Quirofano {active_surgery.operating_room.name if active_surgery.operating_room else ""}',
            SurgeryStatus.IN_URPA: 'URPA (Recuperacion)',
            SurgeryStatus.RECOVERY: 'URPA (Recuperacion)',
        }
        patient_location = status_locations.get(active_surgery.status, 'En proceso quirurgico')
    elif allotment.patient.current_location and allotment.patient.current_location != PatientLocation.ROOM:
        patient_away = True
        location_names = {
            PatientLocation.LAB: 'Laboratorio',
            PatientLocation.IMAGING: 'Imagenes/Radiologia',
            PatientLocation.THERAPY: 'Terapia/Rehabilitacion',
            PatientLocation.CONSULTATION: 'Consulta',
            PatientLocation.EMERGENCY: 'Emergencias',
            PatientLocation.OTHER: 'Fuera de habitacion',
        }
        patient_location = location_names.get(allotment.patient.current_location, 'Fuera de habitacion')
        if allotment.patient.current_location_detail:
            patient_location += f' ({allotment.patient.current_location_detail})'

    context = {
        'title': 'Detalles de Asignación',
        'allotment': allotment,
        'active_surgery': active_surgery,
        'patient_location': patient_location,
        'patient_away': patient_away,
    }
    return render(request, "admin/rooms/allotment_detail.html", context)


@login_required(login_url="/")
def admin_allotment_edit(request, allotment_id):
    """Form to edit existing room allotment."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from rooms.models import Room, RoomAllotment, RoomStatus, FloorShift
    from patients.models import Patient
    from staff.models import MedicalStaff
    from datetime import date

    allotment = get_object_or_404(
        RoomAllotment.objects.select_related('room', 'patient', 'department', 'attending_doctor', 'floor_doctor'),
        id=allotment_id
    )

    # Get all rooms (current room + available rooms)
    rooms = Room.objects.select_related('department').filter(
        is_active=True
    ).order_by('floor', 'room_number')

    # Filter: include current room or rooms with available beds
    rooms = [r for r in rooms if r.id == allotment.room_id or r.available_beds > 0]

    patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')
    doctors = MedicalStaff.objects.select_related('user').filter(
        user__is_active=True
    ).order_by('user__first_name', 'user__last_name')
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get doctors marked as floor doctors
    floor_doctors = list(MedicalStaff.objects.select_related('user').filter(
        user__is_active=True,
        is_floor_doctor=True
    ).order_by('user__first_name', 'user__last_name'))

    # Include current floor doctor if assigned (even if not marked as floor doctor)
    if allotment.floor_doctor_id:
        current_fd_ids = [fd.id for fd in floor_doctors]
        if allotment.floor_doctor_id not in current_fd_ids:
            floor_doctors.insert(0, allotment.floor_doctor)

    context = {
        'title': 'Editar Asignación',
        'allotment': allotment,
        'rooms': rooms,
        'patients': patients,
        'doctors': doctors,
        'floor_doctors': floor_doctors,
        'departments': departments,
    }
    return render(request, "admin/rooms/edit_allotment.html", context)


@login_required(login_url="/")
def admin_rooms_add_room(request):
    """Form to add new room."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from ui.models import GeneralSettings

    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get number of floors from settings
    settings = GeneralSettings.objects.first()
    num_floors = settings.hospital_floors if settings else 5
    floors = list(range(1, num_floors + 1))

    context = {
        'title': 'Nueva Habitacion',
        'departments': departments,
        'floors': floors,
    }
    return render(request, "admin/rooms/add_room.html", context)


@login_required(login_url="/")
def admin_room_detail(request, room_id):
    """Admin room detail view - shows active allotment for a room."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from rooms.models import Room, RoomAllotment, AllotmentStatus

    room = get_object_or_404(
        Room.objects.select_related('department'),
        id=room_id
    )

    # Get the active allotment for this room
    allotment = RoomAllotment.objects.select_related(
        'room', 'room__department', 'patient', 'department',
        'attending_doctor', 'attending_doctor__user', 'created_by'
    ).filter(room=room, status=AllotmentStatus.ACTIVE).first()

    # Occupancy history: chronological movement timeline (admissions, surgery
    # exits/returns, discharges) so a room's entries/exits are fully visible.
    from rooms.models import RoomMovement
    occupancy_movements = RoomMovement.objects.select_related(
        'patient', 'created_by'
    ).filter(room=room).order_by('-occurred_at', '-id')[:200]

    context = {
        'title': 'Detalles de Asignacion',
        'room': room,
        'allotment': allotment,
        'occupancy_movements': occupancy_movements,
    }
    return render(request, "admin/rooms/detail.html", context)


@login_required(login_url="/")
def admin_room_edit(request, room_id):
    """Admin room edit view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from ui.models import GeneralSettings

    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get number of floors from settings
    settings = GeneralSettings.objects.first()
    num_floors = settings.hospital_floors if settings else 5
    floors = list(range(1, num_floors + 1))

    context = {
        'title': 'Editar Habitación',
        'room_id': room_id,
        'departments': departments,
        'floors': floors,
    }
    return render(request, "admin/rooms/edit.html", context)


# =============================================================================
# PATIENTS ADMIN VIEWS
# =============================================================================

@login_required(login_url="/")
def admin_pacientes(request):
    """Main patients list view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from patients.models import Patient, PatientStatus

    # Filter by status
    status_filter = request.GET.get('status', 'active')
    if status_filter == 'inactive':
        patients = Patient.objects.filter(is_active=False).order_by('-created_at')
    elif status_filter == 'all':
        patients = Patient.objects.all().order_by('-created_at')
    else:
        patients = Patient.objects.filter(is_active=True).order_by('-created_at')

    # Statistics (all patients for counts)
    all_patients = Patient.objects.all()
    total_patients = all_patients.count()
    active_count = all_patients.filter(is_active=True).count()
    inactive_count = all_patients.filter(is_active=False).count()
    stable_count = all_patients.filter(medical_status=PatientStatus.STABLE, is_active=True).count()
    observation_count = all_patients.filter(medical_status=PatientStatus.OBSERVATION, is_active=True).count()
    icu_count = all_patients.filter(medical_status=PatientStatus.ICU, is_active=True).count()

    context = {
        'title': 'Pacientes',
        'patients': patients,
        'total_patients': total_patients,
        'active_count': active_count,
        'inactive_count': inactive_count,
        'stable_count': stable_count,
        'observation_count': observation_count,
        'icu_count': icu_count,
        'status_filter': status_filter,
    }
    return render(request, "admin/pacientes/index.html", context)


@login_required(login_url="/")
def admin_pacientes_nuevo(request):
    """Form to add a new patient."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    context = {
        'title': 'Add Patient',
    }
    return render(request, "admin/pacientes/nuevo.html", context)


@login_required(login_url="/")
def admin_pacientes_detalle(request, patient_id):
    """Patient detail view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from patients.models import Patient
    from appointments.models import Appointment
    from django.utils import timezone

    try:
        patient = Patient.objects.get(pk=patient_id)
    except Patient.DoesNotExist:
        from django.http import Http404
        raise Http404("Paciente no encontrado")

    # Get all appointments for this patient
    appointments = Appointment.objects.filter(patient=patient).select_related('doctor__user').order_by('-start_at')

    # Upcoming appointment
    now = timezone.now()
    upcoming_appointment = appointments.filter(start_at__gte=now, status__in=['PENDING', 'CONFIRMED']).order_by('start_at').first()

    # Recent appointments (last 5)
    recent_appointments = appointments[:5]

    context = {
        'title': f'Paciente: {patient.first_name} {patient.last_name}',
        'patient': patient,
        'appointments': appointments,
        'recent_appointments': recent_appointments,
        'upcoming_appointment': upcoming_appointment,
    }
    return render(request, "admin/pacientes/detalle.html", context)


@login_required(login_url="/")
def admin_pacientes_editar(request, patient_id):
    """Patient edit view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from patients.models import Patient

    try:
        patient = Patient.objects.get(pk=patient_id)
    except Patient.DoesNotExist:
        from django.http import Http404
        raise Http404("Paciente no encontrado")

    from billing.models import Insurer
    context = {
        'title': f'Editar Paciente: {patient.first_name} {patient.last_name}',
        'patient': patient,
        'insurers': Insurer.objects.filter(is_active=True).order_by('name'),
    }
    return render(request, "admin/pacientes/editar.html", context)


# =============================================================================
# INVENTORY API VIEWS
# =============================================================================

import json
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_inventory_list(request):
    """List and create inventory items."""
    from ui.models import InventoryItem, InventoryItemCategory

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    if request.method == "GET":
        # Check if requesting next code
        if request.GET.get('next_code'):
            return JsonResponse({'next_code': get_next_inventory_code()})

        items = InventoryItem.objects.filter(is_active=True).select_related('category')
        result = []
        for item in items:
            result.append({
                'id': item.id,
                'code': item.code,
                'name': item.name,
                'description': item.description,
                'storage_instructions': item.storage_instructions,
                'category_id': item.category_id,
                'category_name': item.category.name if item.category else None,
                'price': float(item.price),
                'stock': item.stock,
                'min_stock': item.min_stock,
                'max_stock': item.max_stock,
                'unit': item.unit,
                'location': item.location,
            })
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            from ui.models import InventoryTransaction
            data = json.loads(request.body)
            category = None
            category_id = data.get('category_id')
            if category_id:
                try:
                    category = InventoryItemCategory.objects.get(pk=category_id)
                except InventoryItemCategory.DoesNotExist:
                    pass

            initial_stock = int(data.get('stock') or 0)
            item = InventoryItem.objects.create(
                code=data.get('code'),
                name=data.get('name'),
                description=data.get('description') or '',
                storage_instructions=data.get('storage_instructions') or '',
                category=category,
                price=data.get('price') or 0,
                stock=initial_stock,
                min_stock=data.get('min_stock') or 10,
                max_stock=data.get('max_stock') or 100,
                unit=data.get('unit') or 'unidad',
                location=data.get('location') or '',
            )
            # Create initial transaction if stock > 0
            if initial_stock > 0:
                InventoryTransaction.objects.create(
                    item=item,
                    transaction_type='INITIAL',
                    quantity=initial_stock,
                    previous_stock=0,
                    new_stock=initial_stock,
                    notes='Stock inicial al crear el item',
                    created_by=request.user
                )
            return JsonResponse({'id': item.id, 'message': 'Item creado'}, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET", "PUT", "DELETE"])
def api_inventory_detail(request, pk):
    """Get, update or delete an inventory item."""
    from ui.models import InventoryItem, InventoryItemCategory

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        item = InventoryItem.objects.select_related('category').get(pk=pk)
    except InventoryItem.DoesNotExist:
        return JsonResponse({"error": "Item no encontrado"}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'id': item.id,
            'code': item.code,
            'name': item.name,
            'category_id': item.category_id,
            'category_name': item.category.name if item.category else None,
            'price': float(item.price),
            'stock': item.stock,
            'min_stock': item.min_stock,
            'unit': item.unit,
            'location': item.location,
        })

    elif request.method == "PUT":
        try:
            from ui.models import InventoryTransaction
            from decimal import Decimal
            data = json.loads(request.body)

            # Save previous values for tracking changes
            previous_stock = item.stock
            previous_price = item.price

            item.code = data.get('code', item.code)
            item.name = data.get('name', item.name)
            item.description = data.get('description', item.description)
            item.storage_instructions = data.get('storage_instructions', item.storage_instructions)

            category_id = data.get('category_id')
            if category_id:
                try:
                    item.category = InventoryItemCategory.objects.get(pk=category_id)
                except InventoryItemCategory.DoesNotExist:
                    pass
            elif category_id is None and 'category_id' in data:
                item.category = None

            new_price = Decimal(str(data.get('price'))) if data.get('price') is not None else item.price
            item.price = new_price
            new_stock = data.get('stock') if data.get('stock') is not None else item.stock
            item.stock = new_stock
            item.min_stock = data.get('min_stock') if data.get('min_stock') is not None else item.min_stock
            item.max_stock = data.get('max_stock') if data.get('max_stock') is not None else item.max_stock
            item.unit = data.get('unit') or item.unit
            item.location = data.get('location') if data.get('location') is not None else item.location
            if item.location is None:
                item.location = ''
            item.save()

            # Create transaction if stock changed
            if new_stock != previous_stock:
                quantity = new_stock - previous_stock
                InventoryTransaction.objects.create(
                    item=item,
                    transaction_type='ADJUSTMENT',
                    quantity=quantity,
                    previous_stock=previous_stock,
                    new_stock=new_stock,
                    notes='Ajuste manual de stock',
                    created_by=request.user
                )

            # Create transaction if price changed
            if new_price != previous_price:
                InventoryTransaction.objects.create(
                    item=item,
                    transaction_type='ADJUSTMENT',
                    quantity=0,
                    previous_stock=item.stock,
                    new_stock=item.stock,
                    notes=f'Cambio de precio: ${previous_price} → ${new_price}',
                    created_by=request.user
                )

            return JsonResponse({'message': 'Item actualizado'})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        item.is_active = False
        item.save()
        return JsonResponse({'message': 'Item eliminado'})


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_inventory_categories(request):
    """List and create inventory categories."""
    from ui.models import InventoryItemCategory

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    if request.method == "GET":
        categories = InventoryItemCategory.objects.filter(is_active=True).values('id', 'name', 'color')
        return JsonResponse(list(categories), safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            if not name:
                return JsonResponse({'error': 'El nombre es requerido'}, status=400)

            category, created = InventoryItemCategory.objects.get_or_create(
                name=name,
                defaults={'color': data.get('color', '#2563eb')}
            )
            return JsonResponse({
                'id': category.id,
                'name': category.name,
                'color': category.color,
                'created': created
            }, status=201 if created else 200)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["DELETE"])
def api_inventory_category_detail(request, pk):
    """Delete an inventory category."""
    from ui.models import InventoryItemCategory, InventoryItem

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        category = InventoryItemCategory.objects.get(pk=pk)
    except InventoryItemCategory.DoesNotExist:
        return JsonResponse({"error": "Categoría no encontrada"}, status=404)

    # Set items with this category to null
    InventoryItem.objects.filter(category=category).update(category=None)

    # Delete the category
    category.delete()
    return JsonResponse({'message': 'Categoría eliminada'})


# ============ Units API ============

@login_required(login_url="/")
@require_http_methods(["GET", "POST", "DELETE"])
def api_units(request):
    """List, create, and delete units."""
    from ui.models import Unit

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    if request.method == "GET":
        units = Unit.objects.filter(is_active=True).values('id', 'name')
        return JsonResponse(list(units), safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            if not name:
                return JsonResponse({'error': 'El nombre es requerido'}, status=400)

            unit, created = Unit.objects.get_or_create(name=name)
            return JsonResponse({
                'id': unit.id,
                'name': unit.name,
                'created': created
            }, status=201 if created else 200)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        name = request.GET.get('name', '').strip()
        if not name:
            return JsonResponse({'error': 'El nombre es requerido'}, status=400)

        try:
            unit = Unit.objects.get(name=name)
            unit.delete()
            return JsonResponse({'message': 'Unidad eliminada'})
        except Unit.DoesNotExist:
            return JsonResponse({'error': 'Unidad no encontrada'}, status=404)


@login_required(login_url="/")
@require_http_methods(["DELETE"])
def api_unit_detail(request, pk):
    """Delete a unit."""
    from ui.models import Unit

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        unit = Unit.objects.get(pk=pk)
    except Unit.DoesNotExist:
        return JsonResponse({"error": "Unidad no encontrada"}, status=404)

    unit.delete()
    return JsonResponse({'message': 'Unidad eliminada'})


# ============ Pharmacy API ============

def get_next_pharmacy_code():
    """Generate next pharmacy code in format FM001, FM002, etc. Fills gaps first."""
    from ui.models import PharmacyProduct

    # Get all existing FM codes
    existing_codes = set(
        PharmacyProduct.objects.filter(code__regex=r'^FM\d{3}$')
        .values_list('code', flat=True)
    )

    # Find the first available number (fill gaps)
    num = 1
    while f"FM{num:03d}" in existing_codes:
        num += 1

    return f"FM{num:03d}"


def get_next_inventory_code():
    """Generate next inventory code in format INV001, INV002, etc. Fills gaps first."""
    from ui.models import InventoryItem

    # Get all existing INV codes
    existing_codes = set(
        InventoryItem.objects.filter(code__regex=r'^INV\d{3}$')
        .values_list('code', flat=True)
    )

    # Find the first available number (fill gaps)
    num = 1
    while f"INV{num:03d}" in existing_codes:
        num += 1

    return f"INV{num:03d}"


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_pharmacy_list(request):
    """List and create pharmacy products."""
    from ui.models import PharmacyProduct

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    if request.method == "GET":
        # Check if requesting next code
        if request.GET.get('next_code'):
            return JsonResponse({'next_code': get_next_pharmacy_code()})

        products = PharmacyProduct.objects.filter(is_active=True)
        result = []
        for product in products:
            result.append({
                'id': product.id,
                'code': product.code,
                'name': product.name,
                'generic_name': product.generic_name,
                'category': product.category,
                'price': float(product.price),
                'stock': product.stock,
                'min_stock': product.min_stock,
                'max_stock': product.max_stock,
                'unit': product.unit,
                'description': product.description,
                'storage_instructions': product.storage_instructions,
                'expiry_date': product.expiry_date.isoformat() if product.expiry_date else None,
                'batch_number': product.batch_number,
                'supplier': product.supplier,
                'location': product.location,
                'requires_prescription': product.requires_prescription,
            })
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            expiry_date = data.get('expiry_date')
            if expiry_date:
                from datetime import datetime
                expiry_date = datetime.strptime(expiry_date, '%Y-%m-%d').date()

            # Auto-generate code if not provided
            code = data.get('code')
            if not code:
                code = get_next_pharmacy_code()

            initial_stock = data.get('stock', 0)
            product = PharmacyProduct.objects.create(
                code=code,
                name=data.get('name'),
                generic_name=data.get('generic_name', ''),
                category=data.get('category', ''),
                price=data.get('price', 0),
                stock=initial_stock,
                min_stock=data.get('min_stock', 10),
                max_stock=data.get('max_stock', 100),
                unit=data.get('unit', 'unidad'),
                description=data.get('description', ''),
                storage_instructions=data.get('storage_instructions', ''),
                expiry_date=expiry_date,
                batch_number=data.get('batch_number', ''),
                supplier=data.get('supplier', ''),
                location=data.get('location', ''),
                requires_prescription=data.get('requires_prescription', False),
            )

            # Record initial stock transaction
            if initial_stock > 0:
                from ui.models import PharmacyTransaction
                PharmacyTransaction.objects.create(
                    product=product,
                    transaction_type='RECEIVED',
                    quantity=initial_stock,
                    previous_stock=0,
                    new_stock=initial_stock,
                    reference=f'Stock inicial - {code}',
                    notes='Registro inicial del medicamento',
                    created_by=request.user
                )

            return JsonResponse({'id': product.id, 'code': product.code, 'message': 'Producto creado'}, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET", "PUT", "DELETE"])
def api_pharmacy_detail(request, pk):
    """Get, update or delete a pharmacy product."""
    from ui.models import PharmacyProduct

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        product = PharmacyProduct.objects.get(pk=pk)
    except PharmacyProduct.DoesNotExist:
        return JsonResponse({"error": "Producto no encontrado"}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'id': product.id,
            'code': product.code,
            'name': product.name,
            'generic_name': product.generic_name,
            'category': product.category,
            'price': float(product.price),
            'stock': product.stock,
            'min_stock': product.min_stock,
            'max_stock': product.max_stock,
            'unit': product.unit,
            'description': product.description,
            'storage_instructions': product.storage_instructions,
            'expiry_date': product.expiry_date.isoformat() if product.expiry_date else None,
            'batch_number': product.batch_number,
            'supplier': product.supplier,
            'location': product.location,
            'requires_prescription': product.requires_prescription,
        })

    elif request.method == "PUT":
        try:
            from ui.models import PharmacyTransaction
            from decimal import Decimal
            data = json.loads(request.body)

            # Track changes for transaction
            old_stock = product.stock
            old_price = product.price
            new_stock = data.get('stock', product.stock)
            new_price = Decimal(str(data.get('price'))) if data.get('price') is not None else product.price

            # Code cannot be changed
            product.name = data.get('name', product.name)
            product.generic_name = data.get('generic_name', product.generic_name)
            product.category = data.get('category', product.category)
            product.price = new_price
            product.stock = new_stock
            product.min_stock = data.get('min_stock', product.min_stock)
            product.max_stock = data.get('max_stock', product.max_stock)
            product.unit = data.get('unit', product.unit)
            product.description = data.get('description', product.description)
            product.storage_instructions = data.get('storage_instructions', product.storage_instructions)
            product.batch_number = data.get('batch_number', product.batch_number)
            product.supplier = data.get('supplier', product.supplier)
            product.location = data.get('location', product.location)

            expiry_date = data.get('expiry_date')
            if expiry_date:
                from datetime import datetime
                product.expiry_date = datetime.strptime(expiry_date, '%Y-%m-%d').date()
            elif 'expiry_date' in data and expiry_date is None:
                product.expiry_date = None

            if 'requires_prescription' in data:
                product.requires_prescription = data.get('requires_prescription', False)

            product.save()

            # Record stock change transaction if stock changed
            if old_stock != new_stock:
                quantity = new_stock - old_stock
                if quantity > 0:
                    tx_type = 'RECEIVED'
                    notes = 'Aumento de stock manual'
                else:
                    tx_type = 'ADJUSTMENT'
                    notes = 'Reduccion de stock manual'

                PharmacyTransaction.objects.create(
                    product=product,
                    transaction_type=tx_type,
                    quantity=quantity,
                    previous_stock=old_stock,
                    new_stock=new_stock,
                    reference=f'Edicion - {product.code}',
                    notes=notes,
                    created_by=request.user
                )

            # Record price change transaction
            if new_price != old_price:
                PharmacyTransaction.objects.create(
                    product=product,
                    transaction_type='ADJUSTMENT',
                    quantity=0,
                    previous_stock=product.stock,
                    new_stock=product.stock,
                    reference=f'Cambio precio - {product.code}',
                    notes=f'Cambio de precio: ${old_price} → ${new_price}',
                    created_by=request.user
                )

            return JsonResponse({'message': 'Producto actualizado'})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        # Eliminar realmente el producto de la base de datos
        product.delete()
        return JsonResponse({'message': 'Producto eliminado'})


@login_required(login_url="/")
@require_http_methods(["GET"])
def api_pharmacy_patient_search(request):
    """Search for prescription by code and patient cedula."""
    from ui.models import Prescription, PharmacyProduct
    from patients.models import Patient

    cedula = request.GET.get('cedula', '').strip()
    prescription_code = request.GET.get('prescription_code', '').strip()

    if not cedula:
        return JsonResponse({
            "found": False,
            "message": "Ingrese una cedula"
        })

    # Search for patient by exact cedula
    try:
        patient = Patient.objects.get(
            identity_document=cedula,
            is_active=True
        )
    except Patient.DoesNotExist:
        return JsonResponse({
            "found": False,
            "message": "Paciente no encontrado"
        })

    # If prescription code is provided, search for that specific prescription
    if prescription_code:
        try:
            prescription = Prescription.objects.prefetch_related('medications').get(
                prescription_number=prescription_code,
                is_active=True
            )
        except Prescription.DoesNotExist:
            # Check if prescription exists but is inactive (already used/dispensed)
            inactive_prescription = Prescription.objects.filter(
                prescription_number=prescription_code,
                is_active=False
            ).first()
            if inactive_prescription:
                return JsonResponse({
                    "found": False,
                    "message": f"Receta {prescription_code} ya fue despachada"
                })
            # Check if there's a dispensed pharmacy ticket for this prescription
            from ui.models import PharmacyTicket, PharmacyTicketStatus
            dispensed_ticket = PharmacyTicket.objects.filter(
                prescription__prescription_number=prescription_code,
                status=PharmacyTicketStatus.DISPENSED
            ).first()
            if dispensed_ticket:
                return JsonResponse({
                    "found": False,
                    "message": f"Receta {prescription_code} ya fue despachada"
                })
            return JsonResponse({
                "found": False,
                "message": f"Receta {prescription_code} no encontrada"
            })

        # Validate prescription belongs to this patient
        if prescription.patient_id != patient.id:
            return JsonResponse({
                "found": False,
                "message": "Esta receta no pertenece a este paciente"
            })

        # Get medications and match with pharmacy products
        medications = []
        for med in prescription.medications.all():
            # Try multiple matching strategies to find pharmacy product
            pharmacy_product = None
            med_name = med.name.strip()

            # 1. First try exact match (case-insensitive)
            pharmacy_product = PharmacyProduct.objects.filter(
                name__iexact=med_name,
                is_active=True
            ).first()

            # 2. If not found, try contains match (medication name in product name)
            if not pharmacy_product:
                pharmacy_product = PharmacyProduct.objects.filter(
                    name__icontains=med_name,
                    is_active=True
                ).first()

            # 3. If not found, try reverse contains (product name in medication name)
            if not pharmacy_product:
                # Search products where product name is contained in medication name
                for prod in PharmacyProduct.objects.filter(is_active=True):
                    if prod.name.lower() in med_name.lower():
                        pharmacy_product = prod
                        break

            # 4. If still not found, try matching first word (e.g., "Losartan" matches "Losartan 50mg")
            if not pharmacy_product:
                first_word = med_name.split()[0] if med_name else ""
                if first_word and len(first_word) >= 3:
                    pharmacy_product = PharmacyProduct.objects.filter(
                        name__istartswith=first_word,
                        is_active=True
                    ).first()

            medications.append({
                "id": med.id,
                "name": med.name,
                "dosage": med.dosage,
                "frequency": med.get_frequency_display(),
                "duration": f"{med.duration_value} {med.get_duration_unit_display()}",
                "pharmacy_product_id": pharmacy_product.id if pharmacy_product else None,
                "pharmacy_product_price": float(pharmacy_product.price) if pharmacy_product else None,
                "pharmacy_product_stock": pharmacy_product.stock if pharmacy_product else 0,
                "in_stock": pharmacy_product.stock > 0 if pharmacy_product else False,
            })

        return JsonResponse({
            "found": True,
            "id": patient.id,
            "name": f"{patient.first_name} {patient.last_name}",
            "cedula": patient.identity_document,
            "prescription": {
                "id": prescription.id,
                "code": prescription.prescription_number,
                "date": prescription.date.strftime("%d/%m/%Y"),
                "doctor": f"Dr. {prescription.doctor.first_name} {prescription.doctor.last_name}",
            },
            "medications": medications
        })

    # If no prescription code, just count pending prescriptions
    pending_prescriptions = Prescription.objects.filter(
        patient=patient,
        is_active=True
    ).count()

    if pending_prescriptions == 0:
        return JsonResponse({
            "found": False,
            "message": "Paciente no tiene recetas pendientes"
        })

    return JsonResponse({
        "found": True,
        "id": patient.id,
        "name": f"{patient.first_name} {patient.last_name}",
        "cedula": patient.identity_document,
        "pending_prescriptions": pending_prescriptions
    })


@login_required(login_url="/")
@require_http_methods(["GET"])
def api_pharmacy_ticket_info(request, pk):
    """Get ticket info for pharmacy dispense with medications."""
    from ui.models import PharmacyTicket, PharmacyProduct

    try:
        ticket = PharmacyTicket.objects.select_related('patient', 'prescription').prefetch_related('prescription__medications').get(pk=pk)

        # Get medications and match with pharmacy products
        medications = []
        for med in ticket.prescription.medications.all():
            # Try multiple matching strategies to find pharmacy product
            pharmacy_product = None
            med_name = med.name.strip()

            # 1. First try exact match (case-insensitive)
            pharmacy_product = PharmacyProduct.objects.filter(
                name__iexact=med_name,
                is_active=True
            ).first()

            # 2. If not found, try contains match (medication name in product name)
            if not pharmacy_product:
                pharmacy_product = PharmacyProduct.objects.filter(
                    name__icontains=med_name,
                    is_active=True
                ).first()

            # 3. If not found, try reverse contains (product name in medication name)
            if not pharmacy_product:
                for prod in PharmacyProduct.objects.filter(is_active=True):
                    if prod.name.lower() in med_name.lower():
                        pharmacy_product = prod
                        break

            # 4. If still not found, try matching first word
            if not pharmacy_product:
                first_word = med_name.split()[0] if med_name else ""
                if first_word and len(first_word) >= 3:
                    pharmacy_product = PharmacyProduct.objects.filter(
                        name__istartswith=first_word,
                        is_active=True
                    ).first()

            medications.append({
                "id": med.id,
                "name": med.name,
                "dosage": med.dosage,
                "pharmacy_product_id": pharmacy_product.id if pharmacy_product else None,
                "pharmacy_product_price": float(pharmacy_product.price) if pharmacy_product else None,
                "pharmacy_product_stock": pharmacy_product.stock if pharmacy_product else 0,
                "in_stock": pharmacy_product.stock > 0 if pharmacy_product else False,
            })

        return JsonResponse({
            "success": True,
            "patient_id": ticket.patient.id,
            "patient_name": f"{ticket.patient.first_name} {ticket.patient.last_name}",
            "cedula": ticket.patient.identity_document or "",
            "prescription_code": ticket.prescription.prescription_number,
            "ticket_number": ticket.ticket_number,
            "medications": medications
        })
    except PharmacyTicket.DoesNotExist:
        return JsonResponse({"success": False, "error": "Ticket no encontrado"})


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_pharmacy_sale(request):
    """Create a pharmacy sale."""
    import json
    import traceback
    from decimal import Decimal
    from ui.models import PharmacySale, PharmacySaleItem, PharmacyProduct, PharmacyTicket, PharmacyTransaction, PharmacyTransactionType, Prescription
    from patients.models import Patient

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Invalid JSON"}, status=400)

    try:
        items = data.get("items", [])
        if not items:
            return JsonResponse({"success": False, "error": "No hay items en la venta"}, status=400)

        ticket_id = data.get("ticket_id")
        prescription_id = data.get("prescription_id")
        patient_id = data.get("patient_id")
        subtotal = Decimal(str(data.get("subtotal", 0)))
        tax = Decimal(str(data.get("tax", 0)))
        discount = Decimal(str(data.get("discount", 0)))
        total = Decimal(str(data.get("total", 0)))

        # Server-side validation: Check if any products require prescription
        prescription_required_products = []
        for item in items:
            product_id = item.get("product_id")
            try:
                product = PharmacyProduct.objects.get(pk=product_id)
                if product.requires_prescription:
                    prescription_required_products.append(product.name)
            except PharmacyProduct.DoesNotExist:
                pass

        # Check if we have valid prescription (either via ticket_id or prescription_id)
        has_valid_prescription = ticket_id or prescription_id

        # If any products require prescription, a valid ticket/prescription must be provided
        if prescription_required_products and not has_valid_prescription:
            return JsonResponse({
                "success": False,
                "error": f"Los siguientes medicamentos requieren receta medica: {', '.join(prescription_required_products)}. Por favor ingrese un codigo de receta valido."
            }, status=400)

        # Get ticket if provided
        ticket = None
        if ticket_id:
            try:
                ticket = PharmacyTicket.objects.get(pk=ticket_id)
            except PharmacyTicket.DoesNotExist:
                # If ticket_id was provided but not found, check if we have a valid prescription_id
                if prescription_required_products and not prescription_id:
                    return JsonResponse({
                        "success": False,
                        "error": "El codigo de receta no es valido. Los medicamentos con receta requieren una receta activa."
                    }, status=400)

        # Validate prescription_id if provided (when no ticket but prescription required)
        prescription = None
        if prescription_id and not ticket:
            try:
                prescription = Prescription.objects.get(pk=prescription_id, is_active=True)
            except Prescription.DoesNotExist:
                if prescription_required_products:
                    return JsonResponse({
                        "success": False,
                        "error": "La receta no es valida o ya no esta activa."
                    }, status=400)

        # Get prescription from ticket if we have a ticket
        if ticket and not prescription:
            prescription = ticket.prescription

        # If we have a prescription but no ticket, create a ticket on-the-fly
        # This ensures sales with prescription are properly marked as "Con Receta"
        if prescription and not ticket:
            from ui.models import PharmacyTicketStatus
            from django.utils import timezone
            ticket = PharmacyTicket.objects.create(
                prescription=prescription,
                patient=prescription.patient,
                ticket_number=PharmacyTicket.generate_ticket_number(),
                status=PharmacyTicketStatus.DISPENSED,
                attended_by=request.user,
                attended_at=timezone.now(),
                completed_at=timezone.now()
            )

        # Note: We removed strict medication validation - prescription validation is enough
        # This allows selling any medication if a valid prescription exists

        # Get patient
        patient = None
        if patient_id:
            try:
                patient = Patient.objects.get(pk=patient_id)
            except Patient.DoesNotExist:
                pass

        # Create sale + items inside a transaction so on_commit billing fires after all items exist
        from django.db import transaction as db_transaction
        with db_transaction.atomic():
            sale = PharmacySale.objects.create(
                sale_number=PharmacySale.generate_sale_number(),
                ticket=ticket,
                patient=patient,
                subtotal=subtotal,
                tax=tax,
                discount=discount,
                total=total,
                created_by=request.user
            )

            # Create sale items and update stock
            for item in items:
                product_id = item.get("product_id")
                quantity = item.get("quantity", 1)
                unit_price = Decimal(str(item.get("unit_price", 0)))

                try:
                    product = PharmacyProduct.objects.get(pk=product_id)

                    # Create sale item
                    PharmacySaleItem.objects.create(
                        sale=sale,
                        product=product,
                        quantity=quantity,
                        unit_price=unit_price,
                        subtotal=unit_price * quantity
                    )

                    # Update stock
                    previous_stock = product.stock
                    product.stock = max(0, product.stock - quantity)
                    product.save()

                    # Create transaction record
                    PharmacyTransaction.objects.create(
                        product=product,
                        transaction_type=PharmacyTransactionType.DISPENSED,
                        quantity=-quantity,
                        previous_stock=previous_stock,
                        new_stock=product.stock,
                        reference=sale.sale_number,
                        patient_supplier=f"{patient.first_name} {patient.last_name}" if patient else "",
                        notes=f"Venta {sale.sale_number}",
                        created_by=request.user
                    )
                except PharmacyProduct.DoesNotExist:
                    continue

            # Mark ticket as dispensed if linked
            if ticket:
                from ui.models import PharmacyTicketStatus
                ticket.status = PharmacyTicketStatus.DISPENSED
                ticket.save()

            # Mark prescription as inactive to prevent reuse
            if prescription:
                prescription.is_active = False
                prescription.save()
            elif ticket and ticket.prescription:
                ticket.prescription.is_active = False
                ticket.prescription.save()

        # ── Facturación automática ──────────────────────────────────────────
        if patient:
            try:
                from billing.models import Charge, ChargeType, Invoice, InvoiceStatus
                from rooms.models import RoomAllotment, AllotmentStatus

                # Buscar factura de hospitalización activa primero
                allotment = RoomAllotment.objects.filter(
                    patient=patient, status=AllotmentStatus.ACTIVE
                ).select_related('invoice').first()
                invoice_bill = None
                if allotment and allotment.invoice and allotment.invoice.status == InvoiceStatus.DRAFT:
                    invoice_bill = allotment.invoice

                # Si no está hospitalizado, buscar o crear factura borrador
                if not invoice_bill:
                    invoice_bill = Invoice.objects.filter(
                        patient=patient, status=InvoiceStatus.DRAFT
                    ).order_by('-created_at').first()
                if not invoice_bill:
                    invoice_bill = Charge._get_or_create_draft_invoice(patient)

                # Crear un cobro por cada ítem de la venta
                for item in sale.items.select_related('product').all():
                    product = item.product
                    Charge.objects.create(
                        invoice=invoice_bill,
                        patient=patient,
                        charge_type=ChargeType.PHARMACY,
                        pharmacy_product=product,
                        service=None,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                        subtotal=item.subtotal,
                        description=product.name if product else 'Medicamento',
                        notes=f"Venta #{sale.sale_number}"
                    )
                invoice_bill.recalculate_total()
            except Exception as billing_err:
                import traceback
                traceback.print_exc()
                # No fallar la venta por error de facturación
        # ───────────────────────────────────────────────────────────────────

        return JsonResponse({
            "success": True,
            "sale_id": sale.id,
            "sale_number": sale.sale_number,
            "message": f"Venta {sale.sale_number} completada"
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return JsonResponse({
            "success": False,
            "error": f"Error interno del servidor: {str(e)}"
        }, status=500)


# =============================================================================
# Laboratory API Endpoints
# =============================================================================

@login_required(login_url="/")
@require_http_methods(["GET"])
def api_patient_search(request):
    """Search patients by cedula for scheduling appointments."""
    from ui.models import LabOrder, LabOrderStatus
    from patients.models import Patient
    from datetime import date

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    cedula = request.GET.get('cedula', '').strip()
    if not cedula or len(cedula) < 3:
        return JsonResponse({"error": "Ingrese al menos 3 caracteres"}, status=400)

    # Search for patient by cedula
    patients = Patient.objects.filter(
        is_active=True,
        identity_document__icontains=cedula
    ).order_by('first_name', 'last_name')[:10]

    results = []
    today = date.today()

    for patient in patients:
        # Get pending orders for this patient (not scheduled, not expired)
        pending_orders = LabOrder.objects.filter(
            patient=patient,
            is_active=True,
            status=LabOrderStatus.PENDING,
            scheduled_at__isnull=True
        ).exclude(
            expires_at__lt=today
        ).select_related('exam').prefetch_related('items__exam').order_by('-ordered_at')

        orders_data = []
        for order in pending_orders:
            # Get exams
            exams = []
            for item in order.items.all():
                exams.append({
                    'id': item.exam.id,
                    'name': item.exam.name,
                    'code': item.exam.code,
                    'price': float(item.exam.price),
                })
            if not exams and order.exam:
                exams.append({
                    'id': order.exam.id,
                    'name': order.exam.name,
                    'code': order.exam.code,
                    'price': float(order.exam.price),
                })

            orders_data.append({
                'id': order.id,
                'order_number': order.order_number,
                'category': order.category,
                'exams': exams,
                'total_price': order.total_price,
                'ordered_at': order.ordered_at.isoformat() if order.ordered_at else None,
                'expires_at': order.expires_at.isoformat() if order.expires_at else None,
                'priority': order.priority,
            })

        # Calculate age
        age = None
        if patient.date_of_birth:
            age = today.year - patient.date_of_birth.year
            if (today.month, today.day) < (patient.date_of_birth.month, patient.date_of_birth.day):
                age -= 1

        results.append({
            'id': patient.id,
            'name': f"{patient.first_name} {patient.last_name}",
            'cedula': patient.identity_document,
            'age': age,
            'gender': patient.get_gender_display() if hasattr(patient, 'get_gender_display') else patient.gender,
            'phone': patient.phone if hasattr(patient, 'phone') else '',
            'pending_orders': orders_data,
            'pending_count': len(orders_data),
        })

    return JsonResponse({'patients': results})


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_lab_orders(request):
    """List and create lab orders."""
    from ui.models import LabOrder, LabOrderStatus, MedicalExam
    from datetime import date

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    if request.method == "GET":
        orders = LabOrder.objects.filter(is_active=True).select_related(
            'patient', 'exam', 'created_by'
        ).prefetch_related('items__exam').order_by('-ordered_at')

        # Filter by cedula (patient's identity_document)
        cedula = request.GET.get('cedula', '').strip()
        if cedula:
            orders = orders.filter(
                patient__isnull=False,
                patient__identity_document__icontains=cedula
            )

        # Filter for pending orders only (not expired, not completed, not scheduled)
        pending_only = request.GET.get('pending', '') == '1'
        if pending_only:
            today = date.today()
            orders = orders.filter(
                status=LabOrderStatus.PENDING,
                scheduled_at__isnull=True  # Only show orders not yet scheduled
            ).exclude(
                expires_at__lt=today  # Exclude expired
            )

        result = []
        for order in orders:
            # Get all exams from items
            exams = []
            for item in order.items.all():
                exams.append({
                    'id': item.exam.id,
                    'name': item.exam.name,
                    'code': item.exam.code,
                    'price': float(item.exam.price),
                })
            # Fallback to single exam
            if not exams and order.exam:
                exams.append({
                    'id': order.exam.id,
                    'name': order.exam.name,
                    'code': order.exam.code,
                    'price': float(order.exam.price),
                })

            patient_name = '--'
            patient_initials = '--'
            if order.patient:
                patient_name = f"{order.patient.first_name} {order.patient.last_name}"
                patient_initials = f"{order.patient.first_name[:1]}{order.patient.last_name[:1]}"
            elif order.patient_name:
                patient_name = order.patient_name
                parts = order.patient_name.split()
                if len(parts) >= 2:
                    patient_initials = f"{parts[0][:1]}{parts[1][:1]}"

            result.append({
                'id': order.id,
                'order_number': order.order_number,
                'patient_id': order.patient_id,
                'patient_name': patient_name,
                'patient_initials': patient_initials,
                'category': order.category,
                'exams': exams,
                'exam_id': order.exam_id,
                'exam_name': order.exam.name if order.exam else '--',
                'status': order.status,
                'status_display': order.get_status_display(),
                'priority': order.priority,
                'ordered_at': order.ordered_at.isoformat() if order.ordered_at else None,
                'expires_at': order.expires_at.isoformat() if order.expires_at else None,
                'scheduled_at': order.scheduled_at.isoformat() if order.scheduled_at else None,
                'is_expired': order.is_expired,
                'total_price': order.total_price,
                'turnaround_time': order.turnaround_time,
                'notes': order.notes,
            })

        # Return with wrapper for cedula search
        if cedula:
            return JsonResponse({'orders': result})
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            from ui.models import LabOrderItem, ExamCategory
            data = json.loads(request.body)

            patient_id = data.get('patient_id')
            patient_name = data.get('patient_name', '')
            category = data.get('category', ExamCategory.LABORATORIO)
            exam_ids = data.get('exam_ids', [])
            exam_id = data.get('exam_id')  # Backward compatibility

            # Support both single exam_id and multiple exam_ids
            if not exam_ids and exam_id:
                exam_ids = [exam_id]

            if not exam_ids:
                return JsonResponse({'error': 'Se requiere al menos un examen'}, status=400)

            patient = None
            if patient_id:
                try:
                    patient = Patient.objects.get(pk=patient_id)
                except Patient.DoesNotExist:
                    return JsonResponse({'error': 'Paciente no encontrado'}, status=404)

            # Validate all exams exist and match category
            exams = MedicalExam.objects.filter(pk__in=exam_ids)
            if exams.count() != len(exam_ids):
                return JsonResponse({'error': 'Uno o más exámenes no encontrados'}, status=404)

            for exam in exams:
                if exam.category != category:
                    return JsonResponse({
                        'error': f'El examen "{exam.name}" no corresponde a la categoría {category}'
                    }, status=400)

            # Create order
            first_exam = exams.first()
            order = LabOrder.objects.create(
                patient=patient,
                patient_name=patient_name,
                category=category,
                exam=first_exam,  # Keep first exam for backward compatibility
                referring_doctor=data.get('referring_doctor', ''),
                priority=data.get('priority', 'NORMAL'),
                notes=data.get('notes', ''),
                created_by=request.user,
            )

            # Create order items for multiple exams
            for exam in exams:
                LabOrderItem.objects.create(
                    order=order,
                    exam=exam,
                    quantity=1,
                )

            return JsonResponse({
                'id': order.id,
                'order_number': order.order_number,
                'exam_count': exams.count(),
                'message': 'Orden creada exitosamente'
            }, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def api_lab_order_detail(request, pk):
    """Get, update or delete a lab order."""
    from ui.models import LabOrder, LabOrderStatus
    from datetime import datetime

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        order = LabOrder.objects.select_related('patient', 'exam').get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({"error": "Orden no encontrada"}, status=404)

    if request.method == "GET":
        # Patient details
        patient_data = None
        if order.patient:
            from datetime import date
            age = None
            if order.patient.date_of_birth:
                today = date.today()
                age = today.year - order.patient.date_of_birth.year
                if (today.month, today.day) < (order.patient.date_of_birth.month, order.patient.date_of_birth.day):
                    age -= 1
            patient_data = {
                'id': order.patient.id,
                'name': f"{order.patient.first_name} {order.patient.last_name}",
                'identity_document': order.patient.identity_document,
                'age': age,
                'gender': order.patient.get_gender_display() if hasattr(order.patient, 'get_gender_display') else order.patient.gender,
                'blood_type': order.patient.blood_type if hasattr(order.patient, 'blood_type') else None,
            }

        # Exam details - support both single exam and multiple items
        exam_data = None
        exams_list = []

        # Check for items (multiple exams)
        items = order.items.select_related('exam').all()
        if items.exists():
            for item in items:
                exams_list.append({
                    'id': item.exam.id,
                    'code': item.exam.code,
                    'name': item.exam.name,
                    'category': item.exam.category,
                    'price': float(item.exam.price),
                    'quantity': item.quantity,
                    'subtotal': item.subtotal,
                    'preparation': item.exam.preparation,
                    'delivery_time': item.exam.delivery_time,
                    'notes': item.notes,
                })
        elif order.exam:
            # Fallback to single exam field
            exam_data = {
                'id': order.exam.id,
                'code': order.exam.code,
                'name': order.exam.name,
                'category': order.exam.category,
                'price': float(order.exam.price),
                'preparation': order.exam.preparation,
                'delivery_time': order.exam.delivery_time,
            }
            exams_list.append(exam_data)

        return JsonResponse({
            'id': order.id,
            'order_number': order.order_number,
            'category': order.category,
            'patient': patient_data,
            'patient_name': order.patient_name,
            'exam': exam_data,  # For backward compatibility
            'exams': exams_list,  # New: list of all exams
            'total_price': order.total_price,
            'status': order.status,
            'status_display': order.get_status_display(),
            'priority': order.priority,
            'referring_doctor': order.referring_doctor,
            'notes': order.notes,
            'ordered_at': order.ordered_at.isoformat() if order.ordered_at else None,
            'collected_at': order.collected_at.isoformat() if order.collected_at else None,
            'completed_at': order.completed_at.isoformat() if order.completed_at else None,
            'reported_at': order.reported_at.isoformat() if order.reported_at else None,
        })

    elif request.method == "PUT":
        try:
            data = json.loads(request.body)

            if 'status' in data:
                new_status = data['status']

                # Validar permisos para cambiar a REPORTED
                if new_status == LabOrderStatus.REPORTED:
                    staff = getattr(request.user, 'staff_profile', None)
                    if order.category == ExamCategory.IMAGENES:
                        if not staff or not getattr(staff, 'can_validate_imaging', False):
                            return JsonResponse({
                                'error': 'No tiene permisos para validar resultados de imágenes'
                            }, status=403)
                    else:  # LABORATORIO
                        if not staff or not getattr(staff, 'can_validate_lab', False):
                            return JsonResponse({
                                'error': 'No tiene permisos para validar resultados de laboratorio'
                            }, status=403)

                order.status = new_status

                # Update timestamps based on status change
                if new_status == LabOrderStatus.IN_PROGRESS and not order.collected_at:
                    order.collected_at = timezone.now()
                    order.collected_by = request.user
                elif new_status == LabOrderStatus.COMPLETED and not order.completed_at:
                    order.completed_at = timezone.now()
                elif new_status == LabOrderStatus.REPORTED and not order.reported_at:
                    order.reported_at = timezone.now()
                    order.reported_by = request.user

            if 'priority' in data:
                order.priority = data['priority']
            if 'notes' in data:
                order.notes = data['notes']
            if 'clinical_info' in data:
                order.clinical_info = data['clinical_info']
            if 'referring_doctor' in data:
                order.referring_doctor = data['referring_doctor']

            order.save()
            return JsonResponse({'message': 'Orden actualizada'})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "PATCH":
        # Handle partial updates (scheduling)
        try:
            data = json.loads(request.body)

            if 'scheduled_at' in data:
                scheduled_at_str = data['scheduled_at']
                if scheduled_at_str:
                    # Parse ISO datetime string
                    scheduled_dt = datetime.fromisoformat(scheduled_at_str.replace('Z', '+00:00'))

                    # Validate time is within lab hours
                    from ui.models import GeneralSettings
                    settings = GeneralSettings.objects.first()
                    open_hour = settings.lab_open_hour if settings else 7
                    close_hour = settings.lab_close_hour if settings else 17

                    scheduled_hour = scheduled_dt.hour
                    if scheduled_hour < open_hour or scheduled_hour >= close_hour:
                        return JsonResponse({
                            'error': f'La hora debe estar entre las {open_hour}:00 y las {close_hour}:00'
                        }, status=400)

                    order.scheduled_at = scheduled_dt
                else:
                    order.scheduled_at = None

            order.save()
            message = 'Cita agendada exitosamente' if order.scheduled_at else 'Cita cancelada exitosamente'
            return JsonResponse({
                'id': order.id,
                'order_number': order.order_number,
                'scheduled_at': order.scheduled_at.isoformat() if order.scheduled_at else None,
                'message': message
            })
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        order.is_active = False
        order.save()
        return JsonResponse({'message': 'Orden eliminada'})


@login_required(login_url="/")
@csrf_exempt
@require_POST
def api_lab_order_collect(request, pk):
    """Register sample collection for a lab order."""
    import json
    from ui.models import LabOrder, LabOrderStatus

    try:
        order = LabOrder.objects.get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({'error': 'Orden no encontrada'}, status=404)

    if order.status != LabOrderStatus.PENDING:
        return JsonResponse({'error': 'La orden no esta pendiente de muestra'}, status=400)

    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}

    # Update order with collection info
    order.collected_at = timezone.now()
    order.collected_by = request.user
    order.status = LabOrderStatus.IN_PROGRESS

    if data.get('notes'):
        if order.notes:
            order.notes += f"\n\n[Toma de muestra] {data['notes']}"
        else:
            order.notes = f"[Toma de muestra] {data['notes']}"

    order.save()

    return JsonResponse({
        'success': True,
        'message': 'Muestra registrada exitosamente',
        'order': {
            'id': order.id,
            'order_number': order.order_number,
            'status': order.status,
            'collected_at': order.collected_at.isoformat() if order.collected_at else None,
            'collected_by': order.collected_by.get_full_name() if order.collected_by else None,
        }
    })


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_lab_order_results(request, pk):
    """Get or create/update lab results for an order."""
    from ui.models import LabOrder, LabResult, LabParameter, ResultFlag

    try:
        order = LabOrder.objects.select_related('exam').prefetch_related(
            'items__exam', 'results__parameter'
        ).get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({'error': 'Orden no encontrada'}, status=404)

    if request.method == "GET":
        # Get all parameters for the exams in this order
        exam_ids = []
        if order.items.exists():
            exam_ids = list(order.items.values_list('exam_id', flat=True))
        elif order.exam_id:
            exam_ids = [order.exam_id]

        parameters = LabParameter.objects.filter(
            exam_id__in=exam_ids,
            is_active=True
        ).select_related('exam').order_by('exam__name', 'order', 'name')

        # Get existing results
        existing_results = {r.parameter_id: r for r in order.results.all()}

        params_data = []
        for param in parameters:
            result = existing_results.get(param.id)
            params_data.append({
                'id': param.id,
                'exam_name': param.exam.name,
                'name': param.name,
                'unit': param.unit,
                'reference_min': float(param.reference_min) if param.reference_min else None,
                'reference_max': float(param.reference_max) if param.reference_max else None,
                'reference_text': param.reference_text,
                'reference_range': param.reference_range,
                'order': param.order,
                'result': {
                    'id': result.id if result else None,
                    'value': result.value if result else '',
                    'value_numeric': float(result.value_numeric) if result and result.value_numeric else None,
                    'flag': result.flag if result else ResultFlag.NORMAL,
                    'notes': result.notes if result else '',
                } if result else None
            })

        return JsonResponse({
            'order_id': order.id,
            'order_number': order.order_number,
            'patient_name': order.patient.first_name + ' ' + order.patient.last_name if order.patient else order.patient_name,
            'status': order.status,
            'parameters': params_data,
            'results_count': len(existing_results),
            'total_params': len(params_data),
        })

    elif request.method == "POST":
        # Check if order can be modified
        from ui.models import LabOrderStatus
        if order.status in [LabOrderStatus.COMPLETED, LabOrderStatus.REPORTED]:
            status_text = 'validados' if order.status == LabOrderStatus.REPORTED else 'enviados a validacion'
            return JsonResponse({
                'error': f'Los resultados ya fueron {status_text} y no pueden modificarse'
            }, status=400)

        # Save results
        try:
            data = json.loads(request.body)
            results_data = data.get('results', [])

            saved_count = 0
            for r in results_data:
                param_id = r.get('parameter_id')
                if not param_id:
                    continue

                try:
                    param = LabParameter.objects.get(pk=param_id)
                except LabParameter.DoesNotExist:
                    continue

                value = r.get('value', '').strip()
                value_numeric = r.get('value_numeric')
                notes = r.get('notes', '')

                # Try to parse numeric value from string if not provided
                if value_numeric is None and value:
                    try:
                        value_numeric = float(value.replace(',', '.'))
                    except ValueError:
                        pass

                # Create or update result
                result, created = LabResult.objects.update_or_create(
                    order=order,
                    parameter=param,
                    defaults={
                        'value': value,
                        'value_numeric': value_numeric,
                        'notes': notes,
                        'entered_by': request.user,
                    }
                )
                saved_count += 1

            # Update order status to IN_PROGRESS if was PENDING
            if order.status == LabOrderStatus.PENDING:
                order.status = LabOrderStatus.IN_PROGRESS
                order.save()

            return JsonResponse({
                'success': True,
                'message': f'{saved_count} resultados guardados',
                'saved_count': saved_count,
            })

        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@csrf_exempt
@require_POST
def api_lab_order_validate(request, pk):
    """Validate lab order results (for bacteriologist/radiologist)."""
    from ui.models import LabOrder, LabOrderStatus, ExamCategory

    try:
        order = LabOrder.objects.get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({'error': 'Orden no encontrada'}, status=404)

    # Check permissions
    staff = getattr(request.user, 'staff_profile', None)
    if order.category == ExamCategory.IMAGENES:
        if not staff or not getattr(staff, 'can_validate_imaging', False):
            return JsonResponse({
                'error': 'No tiene permisos para validar resultados de imágenes'
            }, status=403)
    else:  # LABORATORIO
        if not staff or not getattr(staff, 'can_validate_lab', False):
            return JsonResponse({
                'error': 'No tiene permisos para validar resultados de laboratorio'
            }, status=403)

    # Check order has results
    if not order.results.exists():
        return JsonResponse({
            'error': 'La orden no tiene resultados ingresados'
        }, status=400)

    # Validate and report
    order.status = LabOrderStatus.REPORTED
    order.reported_at = timezone.now()
    order.reported_by = request.user
    order.save()

    return JsonResponse({
        'success': True,
        'message': 'Resultados validados y firmados',
        'order': {
            'id': order.id,
            'order_number': order.order_number,
            'status': order.status,
            'reported_at': order.reported_at.isoformat() if order.reported_at else None,
            'reported_by': order.reported_by.get_full_name() if order.reported_by else None,
        }
    })


@login_required(login_url="/")
@csrf_exempt
@require_POST
def api_imaging_report(request, pk):
    """Save imaging diagnostic report (for radiologist). Supports per-item reports."""
    from ui.models import LabOrder, LabOrderStatus, ExamCategory, LabOrderItem, LabOrderItemStatus

    try:
        order = LabOrder.objects.prefetch_related('items').get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({'error': 'Orden no encontrada'}, status=404)

    # Check it's an imaging order
    if order.category not in [ExamCategory.IMAGENES, ExamCategory.FUNCION_ORGANICA]:
        return JsonResponse({'error': 'Esta orden no es de imágenes'}, status=400)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON inválido'}, status=400)

    validate = data.get('validate', False)

    # Check permissions for validation
    if validate:
        staff = getattr(request.user, 'staff_profile', None)
        if not request.user.is_superuser and (not staff or not getattr(staff, 'can_validate_imaging', False)):
            return JsonResponse({
                'error': 'No tiene permisos para validar resultados de imágenes'
            }, status=403)

    # Handle per-item reports (new format)
    items_data = data.get('items', [])
    if items_data:
        for item_data in items_data:
            item_id = item_data.get('id')
            if item_id:
                # Update specific item
                try:
                    item = order.items.get(pk=item_id)
                    item.technique = item_data.get('technique', item.technique or '')
                    item.findings = item_data.get('findings', item.findings or '')
                    item.conclusion = item_data.get('conclusion', item.conclusion or '')
                    item.diagnostic_interpretation = item_data.get('diagnostic_interpretation', item.diagnostic_interpretation or '')

                    if validate:
                        item.status = LabOrderItemStatus.REPORTED
                        item.reported_at = timezone.now()
                        item.reported_by = request.user

                    item.save()
                except LabOrderItem.DoesNotExist:
                    pass
            else:
                # Legacy: update order-level fields
                order.technique = item_data.get('technique', order.technique or '')
                order.findings = item_data.get('findings', order.findings or '')
                order.conclusion = item_data.get('conclusion', order.conclusion or '')
                order.diagnostic_interpretation = item_data.get('diagnostic_interpretation', order.diagnostic_interpretation or '')
    else:
        # Legacy format (single report on order)
        order.technique = data.get('technique', order.technique or '')
        order.findings = data.get('findings', order.findings or '')
        order.conclusion = data.get('conclusion', order.conclusion or '')
        order.diagnostic_interpretation = data.get('diagnostic_interpretation', order.diagnostic_interpretation or '')

    # Update order status if validating
    if validate:
        order.status = LabOrderStatus.REPORTED
        order.reported_at = timezone.now()
        order.reported_by = request.user

    order.save()

    return JsonResponse({
        'success': True,
        'message': 'Informe guardado' + (' y validado' if validate else ''),
        'order': {
            'id': order.id,
            'order_number': order.order_number,
            'status': order.status,
        }
    })


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_imaging_take_exam(request, pk):
    """Mark imaging/ECG exam as taken by technologist and upload images."""
    from ui.models import LabOrder, LabOrderStatus, ExamCategory, ImagingAttachment

    try:
        order = LabOrder.objects.get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({'error': 'Orden no encontrada'}, status=404)

    # Check it's an imaging or organic function order
    if order.category not in [ExamCategory.IMAGENES, ExamCategory.FUNCION_ORGANICA]:
        return JsonResponse({'error': 'Esta orden no es de imágenes o función orgánica'}, status=400)

    # Check order is in a valid state to be taken
    if order.status not in [LabOrderStatus.PENDING, LabOrderStatus.IN_PROGRESS]:
        return JsonResponse({'error': 'Esta orden ya fue completada o cancelada'}, status=400)

    # Handle multipart form data (with files)
    technical_notes = request.POST.get('notes', '').strip()
    uploaded_files = request.FILES.getlist('files')

    # Require at least one image
    if not uploaded_files:
        return JsonResponse({'error': 'Debe subir al menos una imagen del examen'}, status=400)

    # Validate file sizes (max 20MB each)
    MAX_FILE_SIZE = 20 * 1024 * 1024  # 20MB
    for f in uploaded_files:
        if f.size > MAX_FILE_SIZE:
            return JsonResponse({'error': f'El archivo "{f.name}" excede el límite de 20MB'}, status=400)

    # Mark as in progress (images taken, awaiting more or send to specialist)
    order.status = LabOrderStatus.IN_PROGRESS
    order.completed_at = timezone.now()
    order.completed_by = request.user

    # Add technical notes if provided
    if technical_notes:
        existing_notes = order.notes or ''
        if existing_notes:
            order.notes = f"{existing_notes}\n\n[Notas del Tecnólogo - {timezone.now().strftime('%d/%m/%Y %H:%M')}]\n{technical_notes}"
        else:
            order.notes = f"[Notas del Tecnólogo - {timezone.now().strftime('%d/%m/%Y %H:%M')}]\n{technical_notes}"

    order.save()

    # Save uploaded images
    attachments_created = 0
    for uploaded_file in uploaded_files:
        attachment = ImagingAttachment(
            order=order,
            file=uploaded_file,
            file_name=uploaded_file.name,
            file_type=uploaded_file.content_type or '',
            file_size=uploaded_file.size,
            uploaded_by=request.user
        )
        attachment.save()
        attachments_created += 1

    return JsonResponse({
        'success': True,
        'message': f'Examen tomado con {attachments_created} imagen(es) subida(s)',
        'order': {
            'id': order.id,
            'order_number': order.order_number,
            'status': order.status,
        },
        'attachments_count': attachments_created
    })


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_imaging_add_images(request, pk):
    """Add more images to an existing imaging order (technologist). Supports per-item images."""
    from ui.models import LabOrder, LabOrderStatus, ExamCategory, ImagingAttachment, LabOrderItem

    try:
        order = LabOrder.objects.get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({'error': 'Orden no encontrada'}, status=404)

    # Check it's an imaging order
    if order.category not in [ExamCategory.IMAGENES, ExamCategory.FUNCION_ORGANICA]:
        return JsonResponse({'error': 'Esta orden no es de imágenes'}, status=400)

    # Only allow adding images if order is IN_PROGRESS or COMPLETED
    if order.status not in [LabOrderStatus.IN_PROGRESS, LabOrderStatus.COMPLETED, LabOrderStatus.PENDING]:
        return JsonResponse({'error': 'No se pueden agregar imágenes a esta orden'}, status=400)

    # Handle file uploads
    uploaded_files = request.FILES.getlist('files')
    if not uploaded_files:
        return JsonResponse({'error': 'No se recibieron archivos'}, status=400)

    # Get optional item_id (for per-exam images)
    item_id = request.POST.get('item_id')
    order_item = None
    if item_id:
        try:
            order_item = LabOrderItem.objects.get(pk=item_id, order=order)
        except LabOrderItem.DoesNotExist:
            return JsonResponse({'error': 'Item de orden no encontrado'}, status=404)

    # Validate file sizes
    MAX_FILE_SIZE = 20 * 1024 * 1024  # 20MB
    for f in uploaded_files:
        if f.size > MAX_FILE_SIZE:
            return JsonResponse({'error': f'El archivo "{f.name}" excede el límite de 20MB'}, status=400)

    # Save uploaded images
    attachments_created = 0
    for uploaded_file in uploaded_files:
        attachment = ImagingAttachment(
            order=order,
            order_item=order_item,
            file=uploaded_file,
            file_name=uploaded_file.name,
            file_type=uploaded_file.content_type or '',
            file_size=uploaded_file.size,
            uploaded_by=request.user
        )
        attachment.save()
        attachments_created += 1

    # If we uploaded to an item and order is PENDING, update to IN_PROGRESS
    if order.status == LabOrderStatus.PENDING:
        order.status = LabOrderStatus.IN_PROGRESS
        order.save()

    return JsonResponse({
        'success': True,
        'message': f'{attachments_created} imagen(es) agregada(s)',
        'attachments_count': attachments_created
    })


@login_required(login_url="/")
@require_http_methods(["DELETE"])
def api_imaging_delete_image(request, pk):
    """Delete an image from an imaging order (technologist)."""
    from ui.models import ImagingAttachment, LabOrderStatus

    try:
        attachment = ImagingAttachment.objects.select_related('order').get(pk=pk)
    except ImagingAttachment.DoesNotExist:
        return JsonResponse({'error': 'Imagen no encontrada'}, status=404)

    # Only allow deleting if order is IN_PROGRESS
    if attachment.order.status != LabOrderStatus.IN_PROGRESS:
        return JsonResponse({'error': 'No se puede eliminar esta imagen'}, status=400)

    # Delete the file and record
    attachment.file.delete(save=False)
    attachment.delete()

    return JsonResponse({
        'success': True,
        'message': 'Imagen eliminada'
    })


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_imaging_send_to_specialist(request, pk):
    """Send imaging order to specialist for review (change status to COMPLETED)."""
    from ui.models import LabOrder, LabOrderStatus, ExamCategory, ImagingAttachment

    try:
        order = LabOrder.objects.get(pk=pk)
    except LabOrder.DoesNotExist:
        return JsonResponse({'error': 'Orden no encontrada'}, status=404)

    # Check it's an imaging order
    if order.category not in [ExamCategory.IMAGENES, ExamCategory.FUNCION_ORGANICA]:
        return JsonResponse({'error': 'Esta orden no es de imágenes'}, status=400)

    # Only allow sending if order is IN_PROGRESS
    if order.status != LabOrderStatus.IN_PROGRESS:
        return JsonResponse({'error': 'Esta orden no está en proceso'}, status=400)

    # Check there are images uploaded
    if not ImagingAttachment.objects.filter(order=order).exists():
        return JsonResponse({'error': 'Debe subir al menos una imagen antes de enviar'}, status=400)

    # Change status to COMPLETED (ready for specialist)
    order.status = LabOrderStatus.COMPLETED
    order.save()

    return JsonResponse({
        'success': True,
        'message': 'Orden enviada al especialista',
        'order': {
            'id': order.id,
            'order_number': order.order_number,
            'status': order.status,
        }
    })


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_exams(request):
    """List and create medical exams."""
    from ui.models import MedicalExam, ExamCategory

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    if request.method == "GET":
        # Filter by category if provided
        category = request.GET.get('category')
        exams = MedicalExam.objects.filter(is_active=True)

        if category:
            exams = exams.filter(category=category)

        result = []
        for exam in exams.order_by('name'):
            result.append({
                'id': exam.id,
                'code': exam.code,
                'name': exam.name,
                'description': exam.description,
                'category': exam.category,
                'category_display': exam.get_category_display(),
                'sample_type': exam.sample_type,
                'sample_type_display': exam.get_sample_type_display() if exam.sample_type else '',
                'price': float(exam.price),
                'preparation': exam.preparation,
                'delivery_time': exam.delivery_time,
            })
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)

            name = data.get('name', '').strip()
            if not name:
                return JsonResponse({'error': 'El nombre es requerido'}, status=400)

            # Generate code if not provided or use provided
            code = data.get('code', '').strip()
            category = data.get('category', ExamCategory.LABORATORIO)

            if not code:
                # Auto-generate code with LAB/IMG prefix
                prefix = 'IMG' if category == 'IMAGENES' else 'LAB'
                # Find next number
                existing = MedicalExam.objects.filter(code__startswith=prefix).order_by('-code')
                if existing.exists():
                    last_code = existing.first().code
                    try:
                        num = int(last_code[3:]) + 1
                    except ValueError:
                        num = 1
                else:
                    num = 1
                code = f"{prefix}{num:03d}"

            exam = MedicalExam.objects.create(
                code=code,
                name=name,
                description=data.get('description', ''),
                category=data.get('category', ExamCategory.LABORATORIO),
                sample_type=data.get('sample_type', ''),
                price=data.get('price', 0),
                preparation=data.get('preparation', ''),
                delivery_time=data.get('delivery_time', ''),
            )

            return JsonResponse({
                'id': exam.id,
                'code': exam.code,
                'message': 'Examen creado exitosamente'
            }, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET"])
def api_exam_next_code(request):
    """Get the next auto-generated exam code for a category."""
    from ui.models import MedicalExam, ExamCategory

    category = request.GET.get('category', ExamCategory.LABORATORIO)
    prefix = 'IMG' if category == 'IMAGENES' else 'LAB'

    # Find next number
    existing = MedicalExam.objects.filter(code__startswith=prefix).order_by('-code')
    if existing.exists():
        last_code = existing.first().code
        try:
            num = int(last_code[3:]) + 1
        except ValueError:
            num = 1
    else:
        num = 1

    return JsonResponse({'code': f"{prefix}{num:03d}"})


@login_required(login_url="/")
@require_http_methods(["GET", "PUT", "DELETE"])
def api_exam_detail(request, pk):
    """Get, update or delete a medical exam."""
    from ui.models import MedicalExam

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        exam = MedicalExam.objects.get(pk=pk)
    except MedicalExam.DoesNotExist:
        return JsonResponse({"error": "Examen no encontrado"}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'id': exam.id,
            'code': exam.code,
            'name': exam.name,
            'description': exam.description,
            'category': exam.category,
            'category_display': exam.get_category_display(),
            'sample_type': exam.sample_type,
            'sample_type_display': exam.get_sample_type_display() if exam.sample_type else '',
            'price': float(exam.price),
            'preparation': exam.preparation,
            'delivery_time': exam.delivery_time,
        })

    elif request.method == "PUT":
        try:
            data = json.loads(request.body)

            if 'name' in data:
                exam.name = data['name'].strip()
            if 'code' in data:
                exam.code = data['code'].strip()
            if 'description' in data:
                exam.description = data['description']
            if 'category' in data:
                exam.category = data['category']
            if 'sample_type' in data:
                exam.sample_type = data['sample_type']
            if 'price' in data:
                exam.price = data['price']
            if 'preparation' in data:
                exam.preparation = data['preparation']
            if 'delivery_time' in data:
                exam.delivery_time = data['delivery_time']

            exam.save()
            return JsonResponse({'message': 'Examen actualizado'})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        exam.is_active = False
        exam.save()
        return JsonResponse({'message': 'Examen eliminado'})


@require_http_methods(["GET", "POST"])
def api_exam_parameters(request, pk):
    """List and create parameters for an exam."""
    from ui.models import MedicalExam, LabParameter

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        exam = MedicalExam.objects.get(pk=pk)
    except MedicalExam.DoesNotExist:
        return JsonResponse({"error": "Examen no encontrado"}, status=404)

    if request.method == "GET":
        parameters = LabParameter.objects.filter(exam=exam, is_active=True).order_by('order', 'name')
        result = []
        for p in parameters:
            result.append({
                'id': p.id,
                'name': p.name,
                'unit': p.unit,
                'reference_min': float(p.reference_min) if p.reference_min else None,
                'reference_max': float(p.reference_max) if p.reference_max else None,
                'reference_text': p.reference_text,
                'reference_range': p.reference_range,
                'order': p.order,
            })
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()

            if not name:
                return JsonResponse({'error': 'El nombre es requerido'}, status=400)

            # Get next order
            max_order = LabParameter.objects.filter(exam=exam).aggregate(Max('order'))['order__max'] or 0

            param = LabParameter.objects.create(
                exam=exam,
                name=name,
                unit=data.get('unit', ''),
                reference_min=data.get('reference_min') if data.get('reference_min') else None,
                reference_max=data.get('reference_max') if data.get('reference_max') else None,
                reference_text=data.get('reference_text', ''),
                order=max_order + 1,
            )

            return JsonResponse({
                'id': param.id,
                'name': param.name,
                'unit': param.unit,
                'reference_min': float(param.reference_min) if param.reference_min else None,
                'reference_max': float(param.reference_max) if param.reference_max else None,
                'reference_text': param.reference_text,
                'reference_range': param.reference_range,
                'order': param.order,
            }, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@require_http_methods(["PUT", "DELETE"])
def api_exam_parameter_detail(request, pk, param_id):
    """Update or delete a parameter."""
    from ui.models import MedicalExam, LabParameter

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        exam = MedicalExam.objects.get(pk=pk)
        param = LabParameter.objects.get(pk=param_id, exam=exam)
    except (MedicalExam.DoesNotExist, LabParameter.DoesNotExist):
        return JsonResponse({"error": "No encontrado"}, status=404)

    if request.method == "PUT":
        try:
            data = json.loads(request.body)

            if 'name' in data:
                param.name = data['name'].strip()
            if 'unit' in data:
                param.unit = data['unit']
            if 'reference_min' in data:
                param.reference_min = data['reference_min'] if data['reference_min'] else None
            if 'reference_max' in data:
                param.reference_max = data['reference_max'] if data['reference_max'] else None
            if 'reference_text' in data:
                param.reference_text = data['reference_text']
            if 'order' in data:
                param.order = data['order']

            param.save()
            return JsonResponse({'message': 'Parámetro actualizado'})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        param.is_active = False
        param.save()
        return JsonResponse({'message': 'Parámetro eliminado'})


# Medical Options API
@require_http_methods(["GET", "POST"])
def api_medical_options(request):
    """List and create medical options (allergies, medications, conditions, family history)."""
    from ui.models import MedicalOption, MedicalOptionCategory

    if request.method == "GET":
        category = request.GET.get('category')
        options = MedicalOption.objects.filter(is_active=True)
        if category:
            options = options.filter(category=category)

        result = []
        for opt in options:
            result.append({
                'id': opt.id,
                'category': opt.category,
                'category_display': opt.get_category_display(),
                'name': opt.name,
                'name_en': opt.name_en,
                'order': opt.order,
            })
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        if not request.user.is_staff and not request.user.is_superuser:
            return JsonResponse({"error": "No tienes permiso"}, status=403)

        try:
            data = json.loads(request.body)
            category = data.get('category')
            name = data.get('name', '').strip()
            name_en = data.get('name_en', '').strip()

            if not category or not name:
                return JsonResponse({'error': 'Categoría y nombre son requeridos'}, status=400)

            if category not in [c[0] for c in MedicalOptionCategory.choices]:
                return JsonResponse({'error': 'Categoría inválida'}, status=400)

            # Check for duplicates
            if MedicalOption.objects.filter(category=category, name=name).exists():
                return JsonResponse({'error': 'Esta opción ya existe'}, status=400)

            # Get next order number
            max_order = MedicalOption.objects.filter(category=category).aggregate(
                max_order=models.Max('order')
            )['max_order'] or 0

            opt = MedicalOption.objects.create(
                category=category,
                name=name,
                name_en=name_en,
                order=max_order + 1
            )

            return JsonResponse({
                'id': opt.id,
                'category': opt.category,
                'name': opt.name,
                'name_en': opt.name_en,
                'order': opt.order,
                'message': 'Opción creada'
            }, status=201)

        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@require_http_methods(["GET", "PUT", "DELETE"])
def api_medical_option_detail(request, pk):
    """Get, update, or delete a medical option."""
    from ui.models import MedicalOption

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        opt = MedicalOption.objects.get(pk=pk)
    except MedicalOption.DoesNotExist:
        return JsonResponse({'error': 'Opción no encontrada'}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'id': opt.id,
            'category': opt.category,
            'category_display': opt.get_category_display(),
            'name': opt.name,
            'name_en': opt.name_en,
            'order': opt.order,
            'is_active': opt.is_active,
        })

    elif request.method == "PUT":
        try:
            data = json.loads(request.body)
            if 'name' in data:
                opt.name = data['name'].strip()
            if 'name_en' in data:
                opt.name_en = data['name_en'].strip()
            if 'order' in data:
                opt.order = data['order']
            if 'is_active' in data:
                opt.is_active = data['is_active']
            opt.save()
            return JsonResponse({'message': 'Opción actualizada'})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        opt.delete()  # Hard delete since it's just configuration
        return JsonResponse({'message': 'Opción eliminada'})


# =============================================================================
# REPORTS VIEWS
# =============================================================================

@login_required(login_url="/")
def admin_reports_appointments(request):
    """Appointments report page with detailed statistics and charts."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from appointments.models import Appointment, AppointmentStatus
    from datetime import timedelta, date
    from django.db.models import Count
    from django.db.models.functions import TruncDate
    from departments.models import Department

    today = date.today()
    month_start = today.replace(day=1)

    # GET filters — default last 30 days
    f_date_from = request.GET.get('date_from', '') or str(today - timedelta(days=30))
    f_date_to   = request.GET.get('date_to', '')   or str(today)
    f_dept      = request.GET.get('department', '')
    f_doctor    = request.GET.get('doctor', '')

    try:
        from datetime import datetime
        filter_from = datetime.strptime(f_date_from, '%Y-%m-%d').date()
        filter_to   = datetime.strptime(f_date_to,   '%Y-%m-%d').date()
    except ValueError:
        filter_from, filter_to = month_start, today

    # Base queryset applying filters
    base_qs = Appointment.objects.select_related('patient', 'doctor__user', 'doctor__job_position__department')
    base_qs = base_qs.filter(start_at__date__gte=filter_from, start_at__date__lte=filter_to)
    if f_dept:
        base_qs = base_qs.filter(doctor__job_position__department_id=f_dept)
    if f_doctor:
        base_qs = base_qs.filter(doctor_id=f_doctor)

    appointments = base_qs.order_by('-start_at')

    # Recent appointments — no date filter, always last 100, only dept/doctor filter
    recent_qs = Appointment.objects.select_related('patient', 'doctor__user')
    if f_dept:
        recent_qs = recent_qs.filter(doctor__job_position__department_id=f_dept)
    if f_doctor:
        recent_qs = recent_qs.filter(doctor_id=f_doctor)
    recent_appointments = recent_qs.order_by('-start_at')[:100]

    # Departments and doctors for filter dropdowns
    from staff.models import Doctor
    all_departments = Department.objects.filter(is_active=True).order_by('name')
    all_doctors = Doctor.objects.filter(is_active=True).select_related('user').order_by('user__last_name')

    # Statistics
    total_appointments = appointments.count()
    completed = appointments.filter(status=AppointmentStatus.ATTENDED).count()
    pending = appointments.filter(status=AppointmentStatus.PENDING).count()
    cancelled = appointments.filter(status=AppointmentStatus.CANCELLED).count()
    today_appointments = Appointment.objects.filter(start_at__date=today).count()

    # Calculate completion rate
    completion_rate = round((completed / total_appointments * 100), 1) if total_appointments > 0 else 0

    # Appointments by day for chart
    daily_data = base_qs.annotate(
        date=TruncDate('start_at')
    ).values('date').annotate(count=Count('id')).order_by('date')

    # Appointments by doctor
    by_doctor = base_qs.values(
        'doctor__user__first_name', 'doctor__user__last_name'
    ).annotate(count=Count('id')).order_by('-count')[:10]

    # Appointments by status
    by_status = base_qs.values('status').annotate(count=Count('id')).order_by('-count')

    # Weekly distribution (by day of week)
    from django.db.models.functions import ExtractWeekDay, ExtractHour
    weekly_data = base_qs.annotate(
        weekday=ExtractWeekDay('start_at')
    ).values('weekday').annotate(count=Count('id')).order_by('weekday')

    weekly_dict = {w['weekday']: w['count'] for w in weekly_data}
    weekly_counts = [weekly_dict.get(i, 0) for i in [2, 3, 4, 5, 6, 7, 1]]  # Mon-Sun

    # Hourly distribution
    hourly_data = base_qs.annotate(
        hour=ExtractHour('start_at')
    ).values('hour').annotate(count=Count('id')).order_by('hour')

    hourly_dict = {h['hour']: h['count'] for h in hourly_data}
    hourly_counts = [hourly_dict.get(h, 0) for h in range(8, 18)]

    # Appointments by type
    by_type = base_qs.values('appointment_type').annotate(count=Count('id')).order_by('-count')

    # Appointments by department — todos los departamentos activos con su conteo
    dept_count_raw = base_qs.values(
        'doctor__job_position__department_id',
        'doctor__job_position__department__name',
    ).annotate(count=Count('id'))
    dept_count_map = {
        r['doctor__job_position__department_id']: r['count']
        for r in dept_count_raw
        if r['doctor__job_position__department_id']
    }
    all_active_depts = Department.objects.filter(is_active=True).order_by('name')
    by_department = sorted(
        [{'name': d.name, 'count': dept_count_map.get(d.id, 0)} for d in all_active_depts],
        key=lambda x: -x['count']
    )[:6]

    # Monthly data — siempre los 12 meses, con 0 si no hay citas
    from django.db.models.functions import TruncMonth
    from datetime import timedelta as _td, date as _date_cls
    twelve_months_ago = today - _td(days=365)
    monthly_raw = Appointment.objects.filter(
        start_at__date__gte=twelve_months_ago
    ).annotate(month=TruncMonth('start_at')).values('month').annotate(
        total=Count('id'),
        completed=Count('id', filter=Q(status=AppointmentStatus.ATTENDED)),
        cancelled=Count('id', filter=Q(status=AppointmentStatus.CANCELLED)),
    ).order_by('month')
    # Indexar por (año, mes)
    monthly_dict = {}
    for r in monthly_raw:
        if r['month']:
            monthly_dict[(r['month'].year, r['month'].month)] = r
    # Construir lista de 12 meses consecutivos terminando en el mes actual
    monthly_data = []
    for i in range(11, -1, -1):
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1
        key = (y, m)
        r = monthly_dict.get(key, {})
        monthly_data.append({
            'month': _date_cls(y, m, 1).strftime('%b'),
            'total': r.get('total', 0),
            'completed': r.get('completed', 0),
            'cancelled': r.get('cancelled', 0),
        })

    # Detailed doctor stats
    # Top 5 doctores activos — ordenados por total de citas de todos los tiempos
    from datetime import timedelta as _td30
    from staff.models import Doctor as _Doctor
    _doc_from = today - _td30(days=30)

    active_doctors = _Doctor.objects.filter(is_active=True).select_related(
        'user', 'job_position__department'
    ).annotate(
        all_time_count=Count('appointments')
    ).order_by('-all_time_count')[:5]

    doctor_detailed = []
    for _doc in active_doctors:
        _dq = Appointment.objects.filter(
            doctor=_doc,
            start_at__date__gte=_doc_from,
            start_at__date__lte=today,
        )
        _total = _dq.count()
        _completed = _dq.filter(status=AppointmentStatus.ATTENDED).count()
        _cancelled = _dq.filter(status=AppointmentStatus.CANCELLED).count()
        _noshow    = _dq.filter(status=AppointmentStatus.NO_SHOW).count()
        _rate = round((_completed / _total * 100), 1) if _total > 0 else 0
        _dept = '—'
        if hasattr(_doc, 'job_position') and _doc.job_position and _doc.job_position.department:
            _dept = _doc.job_position.department.name
        doctor_detailed.append({
            'name':       f"Dr. {_doc.user.last_name}",
            'department': _dept,
            'total':      _total,
            'completed':  _completed,
            'cancelled':  _cancelled,
            'noshow':     _noshow,
            'rate':       _rate,
        })

    context = {
        'title': 'Reporte de Citas',
        'active_nav': 'reports_appointments',
        'stats': {
            'total': total_appointments,
            'completed': completed,
            'pending': pending,
            'cancelled': cancelled,
            'today': today_appointments,
            'completion_rate': completion_rate,
        },
        'daily_data': list(daily_data),
        'monthly_data': monthly_data,
        'by_doctor': list(by_doctor),
        'by_department': list(by_department),
        'by_status': list(by_status),
        'by_type': list(by_type),
        'weekly_counts': weekly_counts,
        'hourly_counts': hourly_counts,
        'doctor_detailed': doctor_detailed,
        'appointments': recent_appointments,
        'today': today,
        'month_start': month_start,
        'all_departments': all_departments,
        'all_doctors': all_doctors,
        'f_date_from': f_date_from,
        'f_date_to': f_date_to,
        'f_dept': f_dept,
        'f_doctor': f_doctor,
    }
    return render(request, "admin/reports/appointments.html", context)


@login_required(login_url="/")
def admin_reports_financial(request):
    """Financial report page with revenue and expense statistics."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    import json as _json
    from billing.models import Invoice, InvoiceStatus
    from departments.models import Department
    from django.db.models import Sum, Count, Q
    from django.db.models.functions import TruncMonth
    from datetime import date as _date_cls, timedelta as _td

    today = _date_cls.today()
    month_start = today.replace(day=1)

    # Date filter
    _dfrom_str = request.GET.get('date_from', '')
    _dto_str = request.GET.get('date_to', '')
    try:
        filter_from = _date_cls.fromisoformat(_dfrom_str) if _dfrom_str else today.replace(month=1, day=1)
    except Exception:
        filter_from = today.replace(month=1, day=1)
    try:
        filter_to = _date_cls.fromisoformat(_dto_str) if _dto_str else today
    except Exception:
        filter_to = today

    # Revenue statistics (all-time for overview cards)
    total_revenue = Invoice.objects.filter(status=InvoiceStatus.PAID).aggregate(total=Sum('amount'))['total'] or 0
    month_revenue = Invoice.objects.filter(
        status=InvoiceStatus.PAID, created_at__date__gte=month_start
    ).aggregate(total=Sum('amount'))['total'] or 0
    pending_amount = Invoice.objects.filter(status=InvoiceStatus.ISSUED).aggregate(total=Sum('amount'))['total'] or 0

    total_invoices = Invoice.objects.count()
    paid_invoices = Invoice.objects.filter(status=InvoiceStatus.PAID).count()
    pending_invoices = Invoice.objects.filter(status=InvoiceStatus.ISSUED).count()

    # 12 months of monthly revenue (fill zeros)
    monthly_raw = Invoice.objects.filter(
        status=InvoiceStatus.PAID
    ).annotate(month=TruncMonth('created_at')).values('month').annotate(
        total=Sum('amount'),
        cash=Sum('amount', filter=Q(payment_method='CASH')),
        card=Sum('amount', filter=Q(payment_method='CARD')),
        transfer=Sum('amount', filter=Q(payment_method='TRANSFER')),
        insurance=Sum('amount', filter=Q(payment_method='INSURANCE')),
    ).order_by('month')

    monthly_dict = {}
    for r in monthly_raw:
        if r['month']:
            monthly_dict[(r['month'].year, r['month'].month)] = r

    monthly_data = []
    for i in range(11, -1, -1):
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1
        key = (y, m)
        r = monthly_dict.get(key, {})
        monthly_data.append({
            'month': _date_cls(y, m, 1).strftime('%b'),
            'total': float(r.get('total') or 0),
            'cash': float(r.get('cash') or 0),
            'card': float(r.get('card') or 0),
            'transfer': float(r.get('transfer') or 0),
            'insurance': float(r.get('insurance') or 0),
        })

    # Revenue by department (top 6)
    dept_rev_raw = Invoice.objects.filter(
        status=InvoiceStatus.PAID
    ).values('department__name').annotate(total=Sum('amount')).order_by('-total')[:6]
    dept_total = sum(float(d['total'] or 0) for d in dept_rev_raw)
    by_department = []
    for d in dept_rev_raw:
        t = float(d['total'] or 0)
        by_department.append({
            'name': d['department__name'] or 'General',
            'total': t,
            'pct': round(t / dept_total * 100) if dept_total > 0 else 0,
        })

    # Recent invoices
    recent_invoices = Invoice.objects.select_related('patient', 'department').order_by('-created_at')[:20]

    # Payment status breakdown
    payment_status_qs = Invoice.objects.values('status').annotate(count=Count('id'))
    status_counts = {s['status']: s['count'] for s in payment_status_qs}
    total_sc = sum(status_counts.values()) or 1
    payment_status_pct = {
        'paid': round(status_counts.get('PAID', 0) / total_sc * 100),
        'pending': round(status_counts.get('ISSUED', 0) / total_sc * 100),
        'cancelled': round(status_counts.get('CANCELLED', 0) / total_sc * 100),
    }

    context = {
        'title': 'Reporte Financiero',
        'active_nav': 'reports_financial',
        'stats': {
            'total_revenue': total_revenue,
            'month_revenue': month_revenue,
            'pending_amount': pending_amount,
            'total_invoices': total_invoices,
            'paid_invoices': paid_invoices,
            'pending_invoices': pending_invoices,
        },
        'monthly_data_json': _json.dumps(monthly_data),
        'by_department_json': _json.dumps(by_department),
        'payment_status': payment_status_pct,
        'invoices': recent_invoices,
        'today': today,
        'month_start': month_start,
        'filter_from': filter_from,
        'filter_to': filter_to,
    }
    return render(request, "admin/reports/financial.html", context)




# ==================== SURGERY VIEWS ====================

@login_required(login_url="/")
def admin_surgeries(request):
    """List all surgeries for admin."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import Surgery, SurgeryStatus, SurgeryType, OperatingRoom
    from staff.models import MedicalStaff, StaffType
    from datetime import date

    today = date.today()

    # Get all surgeries
    surgeries = Surgery.objects.select_related(
        'patient', 'surgeon', 'operating_room', 'anesthesiologist'
    ).order_by('-scheduled_date', 'scheduled_start')

    # Get filter options
    operating_rooms = OperatingRoom.objects.filter(is_active=True)
    surgeons = MedicalStaff.objects.filter(staff_type=StaffType.DOCTOR, is_active=True)

    # Stats
    today_surgeries = surgeries.filter(scheduled_date=today).count()
    pending = surgeries.filter(status=SurgeryStatus.SCHEDULED).count()
    in_progress = surgeries.filter(status__in=[SurgeryStatus.PREOP, SurgeryStatus.IN_OR]).count()
    completed_today = surgeries.filter(scheduled_date=today, status=SurgeryStatus.COMPLETED).count()

    context = {
        'surgeries': surgeries[:50],
        'operating_rooms': operating_rooms,
        'surgeons': surgeons,
        'surgery_types': SurgeryType.choices,
        'surgery_statuses': SurgeryStatus.choices,
        'today_surgeries': today_surgeries,
        'pending': pending,
        'in_progress': in_progress,
        'completed_today': completed_today,
        'today': today,
    }
    return render(request, "admin/surgery/list.html", context)


@login_required(login_url="/")
def admin_surgery_new(request):
    """Create new surgery."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import OperatingRoom, SurgeryType, SurgeryPriority
    from staff.models import MedicalStaff, StaffType
    from patients.models import Patient
    from departments.models import Department

    operating_rooms = OperatingRoom.objects.filter(is_active=True)
    # Only doctors with surgical privileges
    surgeons = MedicalStaff.objects.filter(
        staff_type=StaffType.DOCTOR,
        is_active=True,
        has_surgical_privileges=True
    ).select_related('user')
    # Anesthesiologists - doctors with anesthesiology specialty
    anesthesiologists = MedicalStaff.objects.filter(
        staff_type=StaffType.DOCTOR,
        is_active=True,
        specialty__icontains='anestesi'
    ).select_related('user')
    patients = Patient.objects.filter(is_active=True).order_by('last_name', 'first_name')
    departments = Department.objects.filter(is_active=True)

    context = {
        'operating_rooms': operating_rooms,
        'surgeons': surgeons,
        'anesthesiologists': anesthesiologists,
        'patients': patients,
        'departments': departments,
        'surgery_types': SurgeryType.choices,
        'surgery_priorities': SurgeryPriority.choices,
    }
    return render(request, "admin/surgery/new.html", context)


@login_required(login_url="/")
def admin_surgery_calendar(request):
    """Surgery calendar view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import OperatingRoom

    operating_rooms = OperatingRoom.objects.filter(is_active=True)

    context = {
        'operating_rooms': operating_rooms,
    }
    return render(request, "admin/surgery/calendar.html", context)


@login_required(login_url="/")
def admin_surgery_detail(request, surgery_id):
    """Surgery detail view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import Surgery, SurgeryStatus, SurgeryAuditLog, PreopChecklistItem
    from departments.models import DepartmentUnit, DepartmentUnitType
    from rooms.models import Room, RoomStatus

    surgery = get_object_or_404(
        Surgery.objects.select_related(
            'patient', 'surgeon', 'anesthesiologist', 'operating_room', 'created_by',
            'preop_unit', 'recovery_unit', 'room_allotment__room'
        ).prefetch_related('team_members__staff', 'checklist_items'),
        pk=surgery_id
    )

    # Checklist progress
    checklist_total = surgery.checklist_items.count()
    checklist_completed = surgery.checklist_items.filter(completed=True).count()
    checklist_percentage = int((checklist_completed / checklist_total * 100) if checklist_total > 0 else 0)

    # Get available checklist items (not already added to this surgery)
    existing_items = set(surgery.checklist_items.values_list('item', flat=True))
    available_checklist_items = [
        {'code': code, 'label': label}
        for code, label in PreopChecklistItem.choices
        if code not in existing_items
    ]

    # Audit logs for this surgery (ordered by most recent first)
    audit_logs = SurgeryAuditLog.objects.filter(surgery=surgery).select_related('performed_by').order_by('-timestamp')

    # Get URPA units for recovery modal
    urpa_units = DepartmentUnit.objects.filter(
        unit_type=DepartmentUnitType.RECOVERY,
        is_active=True
    ).select_related('department')

    # Get hospitalization rooms for "En Habitacion" status
    hospitalization_rooms = Room.objects.filter(
        status=RoomStatus.AVAILABLE,
        is_active=True
    ).exclude(room_type='RECOVERY').select_related('department')

    context = {
        'surgery': surgery,
        'surgery_statuses': SurgeryStatus.choices,
        'checklist_total': checklist_total,
        'checklist_completed': checklist_completed,
        'checklist_percentage': checklist_percentage,
        'audit_logs': audit_logs,
        'available_checklist_items': available_checklist_items,
        'urpa_units': urpa_units,
        'hospitalization_rooms': hospitalization_rooms,
    }
    return render(request, "admin/surgery/detail.html", context)


@login_required(login_url="/")
def admin_surgery_edit(request, surgery_id):
    """Edit surgery view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import Surgery, OperatingRoom, SurgeryType, SurgeryPriority, PreopChecklistItem
    from staff.models import MedicalStaff, StaffType

    surgery = get_object_or_404(Surgery, pk=surgery_id)
    operating_rooms = OperatingRoom.objects.filter(is_active=True)
    doctors = MedicalStaff.objects.filter(staff_type=StaffType.DOCTOR, is_active=True)

    # Get available checklist items (not already added to this surgery)
    existing_items = set(surgery.checklist_items.values_list('item', flat=True))
    available_checklist_items = [
        {'code': code, 'label': label}
        for code, label in PreopChecklistItem.choices
        if code not in existing_items
    ]

    context = {
        'surgery': surgery,
        'operating_rooms': operating_rooms,
        'surgeons': doctors,
        'anesthesiologists': doctors,
        'surgery_types': SurgeryType.choices,
        'surgery_priorities': SurgeryPriority.choices,
        'available_checklist_items': available_checklist_items,
    }
    return render(request, "admin/surgery/edit.html", context)


@login_required(login_url="/")
def admin_operating_rooms(request):
    """List operating rooms."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import (
        OperatingRoom, OperatingRoomStatus, OperatingRoomType,
        OperatingRoomEquipment, SurgeryClassification, EmergencyPriority
    )
    from departments.models import Department, DepartmentUnit
    from staff.models import MedicalStaff, StaffType

    rooms = OperatingRoom.objects.select_related(
        'department', 'unit', 'coordinator', 'head_nurse'
    ).prefetch_related('equipment', 'allowed_surgery_types').order_by('code')
    departments = Department.objects.filter(is_active=True)
    units = DepartmentUnit.objects.filter(is_active=True).select_related('department')

    # Staff for coordinator/nurse selection
    doctors = MedicalStaff.objects.filter(
        is_active=True, staff_type=StaffType.DOCTOR
    ).select_related('user')
    nurses = MedicalStaff.objects.filter(
        is_active=True, staff_type=StaffType.NURSE
    ).select_related('user')

    # Stats
    available = rooms.filter(status=OperatingRoomStatus.AVAILABLE).count()
    in_use = rooms.filter(status=OperatingRoomStatus.IN_USE).count()
    maintenance = rooms.filter(status__in=[
        OperatingRoomStatus.MAINTENANCE,
        OperatingRoomStatus.CLEANING,
        OperatingRoomStatus.STERILIZATION
    ]).count()

    context = {
        'rooms': rooms,
        'departments': departments,
        'units': units,
        'doctors': doctors,
        'nurses': nurses,
        # Choices
        'room_statuses': OperatingRoomStatus.choices,
        'room_types': OperatingRoomType.choices,
        'equipment_types': OperatingRoomEquipment.EquipmentType.choices,
        'surgery_classifications': SurgeryClassification.choices,
        'emergency_priorities': EmergencyPriority.choices,
        # Stats
        'available': available,
        'in_use': in_use,
        'maintenance': maintenance,
    }
    return render(request, "admin/surgery/operating_rooms.html", context)


@login_required(login_url="/")
def admin_operating_room_detail(request, room_id):
    """Operating room detail."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import (
        OperatingRoom, OperatingRoomStatus, Surgery,
        OperatingRoomType, OperatingRoomEquipment, SurgeryClassification, EmergencyPriority,
        OperatingRoomMaintenanceLog
    )
    from departments.models import Department, DepartmentUnit
    from staff.models import MedicalStaff, StaffType
    from datetime import date

    room = get_object_or_404(
        OperatingRoom.objects.select_related('department', 'unit', 'coordinator', 'head_nurse')
        .prefetch_related('equipment', 'allowed_surgery_types', 'maintenance_logs'),
        pk=room_id
    )

    # Get surgeries for this room
    today = date.today()
    today_surgeries = Surgery.objects.filter(
        operating_room=room, scheduled_date=today
    ).select_related('patient', 'surgeon').order_by('scheduled_start')

    upcoming_surgeries = Surgery.objects.filter(
        operating_room=room, scheduled_date__gt=today
    ).select_related('patient', 'surgeon').order_by('scheduled_date', 'scheduled_start')[:10]

    # Past surgeries - history
    past_surgeries = Surgery.objects.filter(
        operating_room=room, scheduled_date__lt=today
    ).select_related('patient', 'surgeon').order_by('-scheduled_date', '-scheduled_start')[:20]

    # Data for editing
    departments = Department.objects.filter(is_active=True)
    units = DepartmentUnit.objects.filter(is_active=True).select_related('department')
    doctors = MedicalStaff.objects.filter(is_active=True, staff_type=StaffType.DOCTOR).select_related('user')
    nurses = MedicalStaff.objects.filter(is_active=True, staff_type=StaffType.NURSE).select_related('user')

    # Maintenance logs - all types
    maintenance_logs = room.maintenance_logs.exclude(
        maintenance_type__in=['CLEANING', 'STERILIZATION']
    ).order_by('-performed_at')[:20]

    # Cleaning logs - only cleaning and sterilization
    cleaning_logs = room.maintenance_logs.filter(
        maintenance_type__in=['CLEANING', 'STERILIZATION']
    ).order_by('-performed_at')[:20]

    context = {
        'room': room,
        'departments': departments,
        'units': units,
        'doctors': doctors,
        'nurses': nurses,
        'room_statuses': OperatingRoomStatus.choices,
        'room_types': OperatingRoomType.choices,
        'equipment_types': OperatingRoomEquipment.EquipmentType.choices,
        'surgery_classifications': SurgeryClassification.choices,
        'emergency_priorities': EmergencyPriority.choices,
        'today_surgeries': today_surgeries,
        'upcoming_surgeries': upcoming_surgeries,
        'past_surgeries': past_surgeries,
        'maintenance_logs': maintenance_logs,
        'cleaning_logs': cleaning_logs,
    }
    return render(request, "admin/surgery/operating_room_detail.html", context)


@login_required(login_url="/")
def admin_operating_room_form(request, room_id=None):
    """Create or edit operating room."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from surgery.models import (
        OperatingRoom, OperatingRoomStatus, OperatingRoomType,
        OperatingRoomEquipment, SurgeryClassification, EmergencyPriority,
        OperatingRoomStaff, OperatingRoomStaffRole
    )
    from departments.models import Department, DepartmentUnit
    from staff.models import MedicalStaff, StaffType

    room = None
    room_equipment = []
    room_surgery_types = []
    room_staff = []

    if room_id:
        room = get_object_or_404(
            OperatingRoom.objects.select_related('department', 'unit', 'coordinator', 'head_nurse')
            .prefetch_related('equipment', 'allowed_surgery_types', 'staff_team'),
            pk=room_id
        )
        room_equipment = list(room.equipment.values_list('equipment_type', flat=True))
        room_surgery_types = list(room.allowed_surgery_types.filter(is_allowed=True).values_list('surgery_classification', flat=True))
        room_staff = list(room.staff_team.filter(is_active=True))

    departments = Department.objects.filter(is_active=True)
    units = DepartmentUnit.objects.filter(is_active=True).select_related('department')
    doctors = MedicalStaff.objects.filter(is_active=True, staff_type=StaffType.DOCTOR).select_related('user')
    nurses = MedicalStaff.objects.filter(is_active=True, staff_type=StaffType.NURSE).select_related('user')

    # Filter staff for operating room: only doctors with surgical privileges
    # and nurses assigned to surgery-related departments

    # Find surgery-related department IDs
    surgery_dept_ids = list(Department.objects.filter(
        Q(code__icontains='cirug') | Q(code__icontains='surgery') |
        Q(name__icontains='cirug') | Q(name__icontains='quirofano')
    ).values_list('id', flat=True))

    # Combine surgical doctors and nurses using Q objects in single query
    all_staff = MedicalStaff.objects.filter(
        is_active=True
    ).filter(
        Q(staff_type=StaffType.DOCTOR, has_surgical_privileges=True) |
        Q(
            staff_type=StaffType.NURSE,
            department_assignments__department_id__in=surgery_dept_ids,
            department_assignments__is_active=True
        )
    ).distinct().select_related('user').order_by('last_name', 'first_name')

    # Generate next code for new rooms
    next_code = OperatingRoom.generate_next_code() if not room_id else None

    context = {
        'room': room,
        'room_equipment': room_equipment,
        'room_surgery_types': room_surgery_types,
        'room_staff': room_staff,
        'departments': departments,
        'units': units,
        'doctors': doctors,
        'nurses': nurses,
        'all_staff': all_staff,
        'next_code': next_code,
        'room_statuses': OperatingRoomStatus.choices,
        'room_types': OperatingRoomType.choices,
        'equipment_types': OperatingRoomEquipment.EquipmentType.choices,
        'surgery_classifications': SurgeryClassification.choices,
        'emergency_priorities': EmergencyPriority.choices,
        'staff_roles': OperatingRoomStaffRole.choices,
    }
    return render(request, "admin/surgery/operating_room_form.html", context)


# Doctor surgery views
@login_required(login_url="/")
def doctor_surgeries(request):
    """Doctor's surgeries list."""
    from surgery.models import Surgery, SurgeryStatus
    from rooms.models import RoomAllotment, FloorShift
    from datetime import date
    from django.db.models import Q

    if not hasattr(request.user, 'staff_profile'):
        return HttpResponseForbidden("No tienes perfil de personal.")

    staff = request.user.staff_profile

    # Only allow access if doctor has surgical privileges
    if not staff.has_surgical_privileges:
        return redirect('doctor-dashboard')

    # Check if doctor is consultation-only (not floor doctor, no hospitalized patients)
    is_floor_doctor = staff.is_floor_doctor
    has_hospitalized = RoomAllotment.objects.filter(
        attending_doctor=staff,
        status='ACTIVE'
    ).exists()
    if not is_floor_doctor and not has_hospitalized:
        messages.warning(request, "No tienes acceso a cirugías. Solo tienes acceso a consultas externas.")
        return redirect('doctor-dashboard')

    today = date.today()

    # Include surgeries where doctor is surgeon OR anesthesiologist
    surgeries = Surgery.objects.filter(
        Q(surgeon=staff) | Q(anesthesiologist=staff)
    ).select_related(
        'patient', 'operating_room', 'anesthesiologist', 'surgeon'
    ).order_by('-scheduled_date', 'scheduled_start')

    # Stats
    today_count = surgeries.filter(scheduled_date=today).count()
    pending = surgeries.filter(status=SurgeryStatus.SCHEDULED).count()
    upcoming = surgeries.filter(scheduled_date__gte=today, status=SurgeryStatus.SCHEDULED).count()

    context = {
        'surgeries': surgeries[:50],
        'surgery_statuses': SurgeryStatus.choices,
        'today_count': today_count,
        'pending': pending,
        'upcoming': upcoming,
        'today': today,
    }
    return render(request, "doctor/surgeries/list.html", context)


@login_required(login_url="/")
def doctor_surgery_calendar(request):
    """Doctor's surgery calendar view."""
    from surgery.models import OperatingRoom

    if not hasattr(request.user, 'staff_profile'):
        return HttpResponseForbidden("No tienes perfil de personal.")

    staff = request.user.staff_profile

    # Only allow access if doctor has surgical privileges
    if not staff.has_surgical_privileges:
        return redirect('doctor-dashboard')

    operating_rooms = OperatingRoom.objects.filter(is_active=True)

    context = {
        'operating_rooms': operating_rooms,
    }
    return render(request, "doctor/surgeries/calendar.html", context)


@login_required(login_url="/")
def doctor_surgery_detail(request, surgery_id):
    """Doctor's surgery detail."""
    from surgery.models import Surgery, SurgeryStatus
    from django.db.models import Q

    if not hasattr(request.user, 'staff_profile'):
        return HttpResponseForbidden("No tienes perfil de personal.")

    staff = request.user.staff_profile

    # Only allow access if doctor has surgical privileges
    if not staff.has_surgical_privileges:
        return redirect('doctor-dashboard')

    # Allow access if doctor is surgeon OR anesthesiologist
    surgery = get_object_or_404(
        Surgery.objects.filter(
            Q(surgeon=staff) | Q(anesthesiologist=staff)
        ).select_related(
            'patient', 'operating_room', 'anesthesiologist', 'surgeon', 'created_by',
            'preop_unit', 'recovery_unit', 'room_allotment__room', 'room_allotment__department'
        ).prefetch_related('team_members__staff__user', 'checklist_items__completed_by'),
        pk=surgery_id
    )

    # Checklist progress
    checklist_total = surgery.checklist_items.count()
    checklist_completed = surgery.checklist_items.filter(completed=True).count()

    # Determine if current user is surgeon or anesthesiologist for this surgery
    is_surgeon = surgery.surgeon == staff
    is_anesthesiologist = surgery.anesthesiologist == staff if surgery.anesthesiologist else False

    context = {
        'surgery': surgery,
        'surgery_statuses': SurgeryStatus.choices,
        'checklist_total': checklist_total,
        'checklist_completed': checklist_completed,
        'is_surgeon': is_surgeon,
        'is_anesthesiologist': is_anesthesiologist,
    }
    return render(request, "doctor/surgeries/detail.html", context)


@login_required(login_url="/")
def admin_reviews_doctors(request):
    """Doctor reviews management page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from ui.models import DoctorReview, ReviewStatus
    from django.db.models import Count, Avg
    from departments.models import Department

    # Get all reviews (excluding hidden for main view)
    reviews = DoctorReview.objects.select_related(
        'doctor__user', 'doctor__job_position__department', 'patient'
    ).all().order_by('-created_at')

    # Get departments for filter
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Calculate statistics
    visible_reviews = reviews.exclude(status=ReviewStatus.HIDDEN)
    total_reviews = visible_reviews.count()
    avg_rating = visible_reviews.aggregate(avg=Avg('rating'))['avg'] or 0

    # Rating distribution
    rating_counts = {}
    for i in range(1, 6):
        rating_counts[i] = visible_reviews.filter(rating=i).count()

    rating_percentages = {}
    for i in range(1, 6):
        rating_percentages[i] = round((rating_counts[i] / total_reviews * 100) if total_reviews > 0 else 0)

    # Count by status
    pending_count = reviews.filter(response='').exclude(status=ReviewStatus.HIDDEN).count()
    flagged_count = reviews.filter(status=ReviewStatus.FLAGGED).count()
    hidden_count = reviews.filter(status=ReviewStatus.HIDDEN).count()

    context = {
        'title': 'Reseñas de Doctores',
        'active_nav': 'reviews_doctors',
        'reviews': reviews,
        'departments': departments,
        'total_reviews': total_reviews,
        'avg_rating': round(avg_rating, 1),
        'rating_counts': rating_counts,
        'rating_percentages': rating_percentages,
        'pending_count': pending_count,
        'flagged_count': flagged_count,
        'hidden_count': hidden_count,
    }
    return render(request, "admin/reviews/doctors.html", context)


@login_required(login_url="/")
def admin_reviews_patients(request):
    """Patient/clinic reviews management page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from ui.models import ClinicReview, ClinicReviewCategory, ClinicReviewService, ReviewStatus
    from django.db.models import Avg

    # Get all reviews
    reviews = ClinicReview.objects.all().order_by('-created_at')

    # Calculate statistics
    visible_reviews = reviews.exclude(status=ReviewStatus.HIDDEN)
    total_reviews = visible_reviews.count()
    avg_rating = visible_reviews.aggregate(avg=Avg('rating'))['avg'] or 0

    # Rating distribution
    rating_counts = {}
    rating_percentages = {}
    for i in range(1, 6):
        rating_counts[i] = visible_reviews.filter(rating=i).count()
        rating_percentages[i] = round((rating_counts[i] / total_reviews * 100) if total_reviews > 0 else 0)

    # Count by status
    pending_count = reviews.filter(status=ReviewStatus.PENDING).count()
    flagged_count = reviews.filter(status=ReviewStatus.FLAGGED).count()
    hidden_count = reviews.filter(status=ReviewStatus.HIDDEN).count()
    approved_count = reviews.filter(status=ReviewStatus.APPROVED).count()

    context = {
        'title': 'Reseñas de Pacientes',
        'active_nav': 'reviews_patients',
        'reviews': reviews,
        'total_reviews': total_reviews,
        'avg_rating': round(avg_rating, 1),
        'rating_counts': rating_counts,
        'rating_percentages': rating_percentages,
        'pending_count': pending_count,
        'flagged_count': flagged_count,
        'hidden_count': hidden_count,
        'approved_count': approved_count,
        'categories': ClinicReviewCategory.choices,
        'service_types': ClinicReviewService.choices,
    }
    return render(request, "admin/reviews/patients.html", context)


@login_required(login_url="/")
def admin_feedback_surveys(request):
    """Feedback and surveys management page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from ui.models import Survey, SurveyResponse, SurveyStatus
    from django.db.models import Avg, Count

    # Get all surveys - use select_related for better performance
    surveys = Survey.objects.all().order_by('-created_at')

    # Calculate overall stats
    total_surveys = surveys.count()
    active_surveys = surveys.filter(status=SurveyStatus.ACTIVE).count()
    total_responses = SurveyResponse.objects.count()
    overall_avg_rating = SurveyResponse.objects.aggregate(avg=Avg('rating'))['avg'] or 0

    # Calculate overall completion rate (responses / target_responses across all active surveys)
    active_survey_list = list(surveys.filter(status=SurveyStatus.ACTIVE))
    total_target = sum(s.target_responses for s in active_survey_list) if active_survey_list else 0
    total_actual = sum(s.response_count for s in active_survey_list) if active_survey_list else 0
    completion_rate = round((total_actual / total_target * 100) if total_target > 0 else 0)

    # Get recent responses
    recent_responses = SurveyResponse.objects.select_related(
        'survey', 'patient'
    ).order_by('-created_at')[:10]

    context = {
        'title': 'Gestión de Encuestas',
        'active_nav': 'feedback_surveys',
        'surveys': surveys,
        'total_surveys': total_surveys,
        'active_surveys': active_surveys,
        'total_responses': total_responses,
        'overall_avg_rating': round(overall_avg_rating, 1),
        'completion_rate': completion_rate,
        'recent_responses': recent_responses,
    }
    return render(request, "admin/feedback/surveys.html", context)


@login_required(login_url="/")
def admin_survey_create(request):
    """Survey create page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    if request.method == "POST":
        import json
        from datetime import date, datetime
        from ui.models import Survey, SurveyQuestion, SurveyStatus
        from departments.models import Department

        try:
            data = json.loads(request.body)

            # Get department if specified
            department = None
            department_id = data.get('department')
            if department_id:
                try:
                    department = Department.objects.get(id=department_id)
                except Department.DoesNotExist:
                    pass

            # Parse dates
            start_date = date.today()
            end_date = date.today()
            if data.get('start_date'):
                start_date = datetime.strptime(data['start_date'], '%Y-%m-%d').date()
            if data.get('end_date'):
                end_date = datetime.strptime(data['end_date'], '%Y-%m-%d').date()

            # Parse scheduled publish date
            scheduled_publish_date = None
            if data.get('scheduled_publish_date'):
                scheduled_publish_date = datetime.strptime(
                    data['scheduled_publish_date'], '%Y-%m-%dT%H:%M'
                )

            # Determine status
            status = SurveyStatus.DRAFT if data.get('is_draft') else SurveyStatus.ACTIVE

            # Create survey
            survey = Survey.objects.create(
                title=data.get('title', ''),
                description=data.get('description', ''),
                department=department,
                status=status,
                target_audience=data.get('target_audience', 'PATIENTS'),
                start_date=start_date,
                end_date=end_date,
                target_responses=data.get('target_responses', 100),
                created_by=request.user,
                anonymous_responses=data.get('anonymous_responses', False),
                show_progress=data.get('show_progress', True),
                allow_editing=data.get('allow_editing', False),
                distribution_email=data.get('distribution_email', True),
                distribution_sms=data.get('distribution_sms', False),
                distribution_kiosk=data.get('distribution_kiosk', True),
                distribution_app=data.get('distribution_app', True),
                scheduled_publish_date=scheduled_publish_date,
            )

            # Create questions
            questions = data.get('questions', [])
            for idx, q in enumerate(questions):
                SurveyQuestion.objects.create(
                    survey=survey,
                    question_text=q.get('text', ''),
                    question_type=q.get('type', 'rating'),
                    is_required=q.get('required', True),
                    options=q.get('options', []),
                    order=idx + 1,
                )

            # Add target employees if specified
            target_employee_ids = data.get('target_employees', [])
            if target_employee_ids:
                from staff.models import MedicalStaff
                target_employees = MedicalStaff.objects.filter(id__in=target_employee_ids)
                survey.target_employees.set(target_employees)

            # If survey is active, create notifications for all patients
            if status == SurveyStatus.ACTIVE:
                from patients.models import Patient, PatientNotification, PatientNotificationType
                patients = Patient.objects.filter(is_active=True)
                notifications_to_create = []
                for patient in patients:
                    notifications_to_create.append(PatientNotification(
                        patient=patient,
                        title='Nueva Encuesta Disponible',
                        message=f'Hay una nueva encuesta disponible: {survey.title}. ¡Tu opinión es importante!',
                        notification_type=PatientNotificationType.SURVEY,
                        data={'survey_id': survey.id}
                    ))
                if notifications_to_create:
                    PatientNotification.objects.bulk_create(notifications_to_create)

            return JsonResponse({
                'success': True,
                'message': 'Encuesta creada exitosamente',
                'survey_id': survey.id
            })

        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': str(e)
            }, status=400)

    # GET request - render the form
    from departments.models import Department
    departments = Department.objects.filter(is_active=True).order_by('name')

    context = {
        'title': 'Crear Encuesta',
        'active_nav': 'feedback_surveys',
        'departments': departments,
    }
    return render(request, "admin/feedback/survey_create.html", context)


@login_required(login_url="/")
def admin_survey_detail(request, survey_id):
    """Survey detail page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from .models import Survey, SurveyResponse, SurveyQuestion
    from django.db.models import Avg

    try:
        survey = Survey.objects.get(id=survey_id)
    except Survey.DoesNotExist:
        from django.http import Http404
        raise Http404("Encuesta no encontrada")

    # Get survey questions
    questions = SurveyQuestion.objects.filter(survey=survey).order_by('order')

    # Get responses for this survey
    responses = SurveyResponse.objects.filter(survey=survey).select_related('patient').order_by('-created_at')
    recent_responses = responses[:5]

    # Calculate stats
    total_responses = responses.count()
    avg_rating = responses.aggregate(avg=Avg('rating'))['avg'] or 0
    completion_rate = round((total_responses / survey.target_responses * 100) if survey.target_responses > 0 else 0)

    context = {
        'title': 'Detalles de Encuesta',
        'active_nav': 'feedback_surveys',
        'survey_id': survey_id,
        'survey': survey,
        'questions': questions,
        'recent_responses': recent_responses,
        'total_responses': total_responses,
        'avg_rating': round(avg_rating, 1),
        'completion_rate': min(completion_rate, 100),
    }
    return render(request, "admin/feedback/survey_detail.html", context)


@login_required(login_url="/")
def admin_survey_edit(request, survey_id):
    """Survey edit page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    from .models import Survey, SurveyQuestion
    from departments.models import Department
    import json

    try:
        survey = Survey.objects.get(id=survey_id)
    except Survey.DoesNotExist:
        from django.http import Http404
        raise Http404("Encuesta no encontrada")

    # Handle POST request to save changes
    if request.method == 'POST':
        try:
            data = json.loads(request.body)

            # Update survey fields
            survey.title = data.get('title', survey.title)
            survey.description = data.get('description', survey.description)
            survey.status = data.get('status', survey.status)

            if data.get('department'):
                survey.department_id = data.get('department')
            else:
                survey.department = None

            # Update dates if provided
            if data.get('start_date'):
                survey.start_date = data.get('start_date')
            if data.get('end_date'):
                survey.end_date = data.get('end_date')
            if data.get('target_responses'):
                survey.target_responses = int(data.get('target_responses'))

            # Update settings
            if 'anonymous_responses' in data:
                survey.anonymous_responses = data.get('anonymous_responses', False)
            if 'show_progress' in data:
                survey.show_progress = data.get('show_progress', True)
            if 'allow_editing' in data:
                survey.allow_editing = data.get('allow_editing', False)

            survey.save()

            # Delete existing questions and create new ones
            SurveyQuestion.objects.filter(survey=survey).delete()

            questions_data = data.get('questions', [])
            for idx, q_data in enumerate(questions_data):
                SurveyQuestion.objects.create(
                    survey=survey,
                    question_text=q_data.get('text', ''),
                    question_type=q_data.get('type', 'rating'),
                    is_required=q_data.get('required', True),
                    options=q_data.get('options', []),
                    order=idx
                )

            return JsonResponse({'success': True, 'message': 'Encuesta actualizada correctamente'})

        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)

    # GET request - render the form
    questions = SurveyQuestion.objects.filter(survey=survey).order_by('order', 'id')
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Prepare questions data for JavaScript
    questions_json = []
    for q in questions:
        questions_json.append({
            'id': q.id,
            'text': q.question_text,
            'type': q.question_type,
            'required': q.is_required,
            'options': q.options or [],
        })

    context = {
        'title': 'Editar Encuesta',
        'active_nav': 'feedback_surveys',
        'survey_id': survey_id,
        'survey': survey,
        'questions': questions,
        'questions_json': json.dumps(questions_json),
        'departments': departments,
    }
    return render(request, "admin/feedback/survey_edit.html", context)


@login_required(login_url="/")
def admin_survey_responses(request, survey_id):
    """Survey responses detail page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    # Fetch the survey
    from .models import Survey, SurveyResponse
    from django.db.models import Avg

    try:
        survey = Survey.objects.get(id=survey_id)
    except Survey.DoesNotExist:
        from django.http import Http404
        raise Http404("Encuesta no encontrada")

    # Fetch all responses for this survey
    responses = SurveyResponse.objects.filter(survey=survey).select_related('patient').order_by('-created_at')

    # Calculate statistics
    total_responses = responses.count()
    avg_rating = responses.aggregate(avg=Avg('rating'))['avg'] or 0
    positive_count = responses.filter(rating__gte=4).count()
    negative_count = responses.filter(rating__lte=2).count()
    neutral_count = responses.filter(rating=3).count()

    positive_percent = round((positive_count / total_responses * 100)) if total_responses > 0 else 0
    negative_percent = round((negative_count / total_responses * 100)) if total_responses > 0 else 0

    # Get departments for filter (from all responses)
    departments = Department.objects.filter(is_active=True)

    context = {
        'title': 'Respuestas de Encuesta',
        'active_nav': 'feedback_surveys',
        'survey_id': survey_id,
        'survey': survey,
        'responses': responses,
        'total_responses': total_responses,
        'avg_rating': round(avg_rating, 1),
        'positive_count': positive_count,
        'negative_count': negative_count,
        'neutral_count': neutral_count,
        'positive_percent': positive_percent,
        'negative_percent': negative_percent,
        'departments': departments,
    }
    return render(request, "admin/feedback/survey_responses.html", context)


@login_required(login_url="/")
def admin_survey_delete(request, survey_id):
    """Delete a survey and all associated responses."""
    from django.http import JsonResponse

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({'success': False, 'message': 'No tienes permiso para eliminar encuestas.'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Método no permitido.'}, status=405)

    from .models import Survey

    try:
        survey = Survey.objects.get(id=survey_id)
        survey_title = survey.title
        # Delete the survey (this will cascade delete all related questions and responses)
        survey.delete()
        return JsonResponse({'success': True, 'message': f'Encuesta "{survey_title}" eliminada correctamente.'})
    except Survey.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Encuesta no encontrada.'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=500)


# =============================================================================
# CALENDAR VIEWS
# =============================================================================

@login_required(login_url="/")
def admin_calendar(request):
    """Calendar view page."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    context = {
        'title': 'Calendario',
        'active_nav': 'calendar',
    }
    return render(request, "admin/calendario/index.html", context)


# ============ Calendar Events API ============

@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_calendar_events(request):
    """List and create calendar events (includes appointments)."""
    from ui.models import CalendarEvent, EventCategory
    from appointments.models import Appointment, AppointmentStatus

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    if request.method == "GET":
        # Optional filters
        start_date = request.GET.get('start_date')
        end_date = request.GET.get('end_date')
        category = request.GET.get('category')
        include_appointments = request.GET.get('include_appointments', 'true') == 'true'

        result = []

        # Get custom calendar events
        if not category or category in ['MEETING', 'TASK']:
            events = CalendarEvent.objects.filter(is_active=True)
            if start_date:
                events = events.filter(date__gte=start_date)
            if end_date:
                events = events.filter(date__lte=end_date)
            if category:
                events = events.filter(category=category)

            for event in events:
                result.append({
                    'id': event.id,
                    'title': event.title,
                    'category': event.category,
                    'category_display': event.get_category_display(),
                    'date': event.date.isoformat(),
                    'start_time': event.start_time.strftime('%H:%M'),
                    'end_time': event.end_time.strftime('%H:%M'),
                    'location': event.location,
                    'description': event.description,
                    'color': event.color,
                    'type': 'event',
                    'editable': True,
                })

        # Get appointments
        if include_appointments and (not category or category == 'APPOINTMENT'):
            appointments = Appointment.objects.select_related(
                'patient', 'doctor', 'doctor__user'
            ).exclude(status=AppointmentStatus.CANCELLED)

            if start_date:
                appointments = appointments.filter(start_at__date__gte=start_date)
            if end_date:
                appointments = appointments.filter(start_at__date__lte=end_date)

            for apt in appointments:
                patient_name = f"{apt.patient.first_name} {apt.patient.last_name}".strip() if apt.patient else "Sin paciente"
                doctor_name = apt.doctor.user.get_full_name() if apt.doctor and apt.doctor.user else "Sin doctor"
                result.append({
                    'id': f'apt_{apt.id}',
                    'title': f"{patient_name}",
                    'category': 'APPOINTMENT',
                    'category_display': 'Cita',
                    'date': apt.start_at.date().isoformat(),
                    'start_time': apt.start_at.strftime('%H:%M'),
                    'end_time': apt.end_at.strftime('%H:%M'),
                    'location': f"Dr. {doctor_name}",
                    'description': apt.reason or '',
                    'color': '#3b82f6',
                    'type': 'appointment',
                    'editable': False,
                    'status': apt.status,
                    'status_display': apt.get_status_display(),
                })

        # Get doctor schedules (from JobPosition)
        include_schedules = request.GET.get('include_schedules', 'true') == 'true'
        if include_schedules and (not category or category == 'SCHEDULE'):
            from staff.models import JobPosition, StaffType
            from datetime import datetime, timedelta

            # Day mapping for work_days field
            DAY_MAP = {
                'MON': 0, 'TUE': 1, 'WED': 2, 'THU': 3, 'FRI': 4, 'SAT': 5, 'SUN': 6
            }

            # Get all active doctor positions with schedules
            doctor_positions = JobPosition.objects.filter(
                staff_type=StaffType.DOCTOR,
                is_active=True
            ).exclude(work_days='').exclude(shift_start_time__isnull=True)

            # Parse date range
            if start_date and end_date:
                range_start = datetime.strptime(start_date, '%Y-%m-%d').date()
                range_end = datetime.strptime(end_date, '%Y-%m-%d').date()
            else:
                # Default to current month
                from datetime import date
                today = date.today()
                range_start = today.replace(day=1)
                range_end = (range_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)

            for position in doctor_positions:
                # Get the staff member name
                staff_name = "Doctor"
                try:
                    staff = position.medicalstaff_set.filter(is_active=True).first()
                    if staff and staff.user:
                        staff_name = f"Dr. {staff.user.get_full_name()}"
                except:
                    pass

                # Parse work days
                work_days_list = [d.strip().upper() for d in position.work_days.split(',') if d.strip()]
                work_day_numbers = [DAY_MAP.get(d) for d in work_days_list if d in DAY_MAP]

                # Generate schedule events for each day in range
                current_date = range_start
                while current_date <= range_end:
                    if current_date.weekday() in work_day_numbers:
                        result.append({
                            'id': f'sched_{position.id}_{current_date.isoformat()}',
                            'title': f"{staff_name}",
                            'category': 'SCHEDULE',
                            'category_display': 'Horario',
                            'date': current_date.isoformat(),
                            'start_time': position.shift_start_time.strftime('%H:%M') if position.shift_start_time else '08:00',
                            'end_time': position.shift_end_time.strftime('%H:%M') if position.shift_end_time else '17:00',
                            'location': position.department.name if position.department else '',
                            'description': f"Turno de trabajo - {position.title}",
                            'color': '#8b5cf6',
                            'type': 'schedule',
                            'editable': False,
                        })
                    current_date += timedelta(days=1)

        # Sort by date and time
        result.sort(key=lambda x: (x['date'], x['start_time']))
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)

            title = data.get('title', '').strip()
            if not title:
                return JsonResponse({'error': 'El título es requerido'}, status=400)

            category = data.get('category', 'MEETING')
            if category not in [c[0] for c in EventCategory.choices]:
                return JsonResponse({'error': 'Categoría inválida'}, status=400)

            date_str = data.get('date')
            if not date_str:
                return JsonResponse({'error': 'La fecha es requerida'}, status=400)

            from datetime import datetime
            event_date = datetime.strptime(date_str, '%Y-%m-%d').date()

            start_time_str = data.get('start_time', '09:00')
            end_time_str = data.get('end_time', '10:00')
            start_time = datetime.strptime(start_time_str, '%H:%M').time()
            end_time = datetime.strptime(end_time_str, '%H:%M').time()

            if end_time <= start_time:
                return JsonResponse({'error': 'La hora de fin debe ser posterior a la hora de inicio'}, status=400)

            event = CalendarEvent.objects.create(
                title=title,
                category=category,
                date=event_date,
                start_time=start_time,
                end_time=end_time,
                location=data.get('location', ''),
                description=data.get('description', ''),
                custom_color=data.get('color', ''),
                created_by=request.user,
            )

            return JsonResponse({
                'id': event.id,
                'title': event.title,
                'message': 'Evento creado exitosamente'
            }, status=201)

        except ValueError as e:
            return JsonResponse({'error': f'Formato de fecha/hora inválido: {str(e)}'}, status=400)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET", "PUT", "DELETE"])
def api_calendar_event_detail(request, pk):
    """Get, update or delete a calendar event."""
    from ui.models import CalendarEvent, EventCategory

    if not request.user.is_staff and not request.user.is_superuser:
        return JsonResponse({"error": "No tienes permiso"}, status=403)

    try:
        event = CalendarEvent.objects.get(pk=pk, is_active=True)
    except CalendarEvent.DoesNotExist:
        return JsonResponse({"error": "Evento no encontrado"}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'id': event.id,
            'title': event.title,
            'category': event.category,
            'category_display': event.get_category_display(),
            'date': event.date.isoformat(),
            'start_time': event.start_time.strftime('%H:%M'),
            'end_time': event.end_time.strftime('%H:%M'),
            'location': event.location,
            'description': event.description,
            'color': event.color,
            'custom_color': event.custom_color,
        })

    elif request.method == "PUT":
        try:
            from datetime import datetime
            data = json.loads(request.body)

            if 'title' in data:
                title = data['title'].strip()
                if not title:
                    return JsonResponse({'error': 'El título es requerido'}, status=400)
                event.title = title

            if 'category' in data:
                category = data['category']
                if category not in [c[0] for c in EventCategory.choices]:
                    return JsonResponse({'error': 'Categoría inválida'}, status=400)
                event.category = category

            if 'date' in data:
                event.date = datetime.strptime(data['date'], '%Y-%m-%d').date()

            if 'start_time' in data:
                event.start_time = datetime.strptime(data['start_time'], '%H:%M').time()

            if 'end_time' in data:
                event.end_time = datetime.strptime(data['end_time'], '%H:%M').time()

            if event.end_time <= event.start_time:
                return JsonResponse({'error': 'La hora de fin debe ser posterior a la hora de inicio'}, status=400)

            if 'location' in data:
                event.location = data['location']

            if 'description' in data:
                event.description = data['description']

            if 'color' in data:
                event.custom_color = data['color']

            event.save()
            return JsonResponse({'message': 'Evento actualizado exitosamente'})

        except ValueError as e:
            return JsonResponse({'error': f'Formato de fecha/hora inválido: {str(e)}'}, status=400)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    elif request.method == "DELETE":
        event.is_active = False
        event.save()
        return JsonResponse({'message': 'Evento eliminado exitosamente'})


# ============ EMAIL VIEWS ============

@login_required(login_url="/")
def admin_email(request):
    """Email inbox view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    context = {
        'title': 'Email',
        'active_nav': 'email',
    }
    return render(request, "admin/email/index.html", context)


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_emails(request):
    """List and create emails."""
    from ui.models import Email, EmailFolder, EmailLabel

    if request.method == "GET":
        folder = request.GET.get('folder', 'INBOX')
        label_id = request.GET.get('label')
        starred = request.GET.get('starred')
        important = request.GET.get('important')
        search = request.GET.get('search', '')

        if folder == 'INBOX':
            emails = Email.objects.filter(recipient=request.user, folder=EmailFolder.INBOX)
        elif folder == 'SENT':
            emails = Email.objects.filter(sender=request.user, folder=EmailFolder.SENT)
        elif folder == 'DRAFT':
            emails = Email.objects.filter(sender=request.user, folder=EmailFolder.DRAFT)
        elif folder == 'BIN':
            emails = Email.objects.filter(
                models.Q(recipient=request.user) | models.Q(sender=request.user),
                folder=EmailFolder.BIN
            )
        elif folder == 'ARCHIVE':
            emails = Email.objects.filter(
                models.Q(recipient=request.user) | models.Q(sender=request.user),
                folder=EmailFolder.ARCHIVE
            )
        else:
            emails = Email.objects.filter(recipient=request.user)

        if starred == 'true':
            emails = emails.filter(is_starred=True)
        if important == 'true':
            emails = emails.filter(is_important=True)
        if label_id:
            emails = emails.filter(labels__id=label_id)
        if search:
            emails = emails.filter(
                models.Q(subject__icontains=search) |
                models.Q(body__icontains=search) |
                models.Q(sender__email__icontains=search)
            )

        result = []
        for email in emails[:50]:
            sender_name = email.sender.get_full_name() if email.sender else "Unknown"
            sender_email = email.sender.email if email.sender else ""
            result.append({
                'id': email.id,
                'sender_name': sender_name,
                'sender_email': sender_email,
                'recipient_email': email.recipient.email if email.recipient else "",
                'subject': email.subject,
                'body_preview': email.body[:150] + '...' if len(email.body) > 150 else email.body,
                'body': email.body,
                'is_read': email.is_read,
                'is_starred': email.is_starred,
                'is_important': email.is_important,
                'folder': email.folder,
                'labels': [{'id': l.id, 'name': l.name, 'color': l.color} for l in email.labels.all()],
                'created_at': email.created_at.isoformat(),
            })
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            recipient_email = data.get('recipient', '').strip()
            recipient_ids = data.get('recipient_ids', [])
            patient_ids = data.get('patient_ids', [])
            department_id = data.get('department_id')
            subject = data.get('subject', '').strip()
            body = data.get('body', '').strip()
            is_draft = data.get('is_draft', False)

            if not subject:
                return JsonResponse({'error': 'El asunto es requerido'}, status=400)

            from users.models import User
            from departments.models import Department, DepartmentStaffAssignment
            from staff.models import MedicalStaff
            from patients.models import Patient

            recipients = []  # List of User objects (employees)
            patient_recipients = []  # List of Patient objects

            # If department is selected, get all users in that department
            if department_id:
                try:
                    department = Department.objects.get(id=department_id, is_active=True)

                    # Get employees through job_position.department
                    staff_in_dept = MedicalStaff.objects.filter(
                        is_active=True,
                        user__isnull=False,
                        user__is_active=True,
                        job_position__department=department
                    ).exclude(user_id=request.user.id).select_related('user')

                    for staff in staff_in_dept:
                        if staff.user not in recipients:
                            recipients.append(staff.user)

                    # Also get from DepartmentStaffAssignment for backwards compatibility
                    assignments = DepartmentStaffAssignment.objects.filter(
                        department=department,
                        is_active=True
                    ).select_related('staff__user')

                    for assignment in assignments:
                        if assignment.staff and assignment.staff.user and assignment.staff.user.is_active:
                            if assignment.staff.user.id != request.user.id and assignment.staff.user not in recipients:
                                recipients.append(assignment.staff.user)

                    if len(recipients) == 0:
                        return JsonResponse({'error': f'El departamento "{department.name}" no tiene empleados activos'}, status=400)
                except Department.DoesNotExist:
                    return JsonResponse({'error': 'Departamento no encontrado'}, status=400)

            # If recipient_ids are provided (employees selected)
            elif recipient_ids:
                users = User.objects.filter(id__in=recipient_ids, is_active=True).exclude(id=request.user.id)
                recipients = list(users)

            # If patient_ids are provided
            elif patient_ids:
                patients = Patient.objects.filter(id__in=patient_ids, is_active=True).exclude(email='')
                patient_recipients = list(patients)

            # If single recipient email provided (backwards compatible)
            elif recipient_email:
                try:
                    recipient = User.objects.get(email=recipient_email)
                    recipients = [recipient]
                except User.DoesNotExist:
                    return JsonResponse({'error': 'Destinatario no encontrado'}, status=400)

            total_recipients = len(recipients) + len(patient_recipients)
            if total_recipients == 0 and not is_draft:
                return JsonResponse({'error': 'Se requiere al menos un destinatario'}, status=400)

            folder = EmailFolder.DRAFT if is_draft else EmailFolder.SENT
            created_emails = []
            sent_real_emails = 0
            failed_real_emails = 0

            # Helper function to send real email
            def send_real_email(to_email, to_name, subj, msg_body):
                """Send a real email via SMTP."""
                from django.core.mail import send_mail
                from django.conf import settings
                import logging
                logger = logging.getLogger(__name__)

                # Skip if no SMTP configured
                if not settings.EMAIL_HOST_USER:
                    return False, "SMTP no configurado"

                try:
                    # Format the message with hospital branding
                    sender_name = request.user.get_full_name() or request.user.username
                    html_message = f"""
                    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                        <div style="background: #3b82f6; color: white; padding: 20px; text-align: center;">
                            <h2 style="margin: 0;">MediCore EMR</h2>
                        </div>
                        <div style="padding: 20px; background: #f9fafb; border: 1px solid #e5e7eb;">
                            <p style="color: #6b7280; font-size: 14px;">
                                De: <strong>{sender_name}</strong> ({request.user.email})
                            </p>
                            <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 15px 0;">
                            <div style="white-space: pre-wrap; color: #1f2937; line-height: 1.6;">
{msg_body}
                            </div>
                        </div>
                        <div style="padding: 15px; background: #f3f4f6; text-align: center; font-size: 12px; color: #6b7280;">
                            Este mensaje fue enviado desde el sistema MediCore EMR
                        </div>
                    </div>
                    """

                    send_mail(
                        subject=subj,
                        message=msg_body,  # Plain text fallback
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[to_email],
                        html_message=html_message,
                        fail_silently=False,
                    )
                    logger.info(f"Email sent successfully to {to_email}")
                    return True, None
                except Exception as e:
                    logger.error(f"Failed to send email to {to_email}: {str(e)}")
                    return False, str(e)

            # For drafts without recipients, create a single draft
            if is_draft and total_recipients == 0:
                email = Email.objects.create(
                    sender=request.user,
                    recipient=None,
                    subject=subject,
                    body=body,
                    folder=folder,
                )
                created_emails.append(email.id)
            else:
                # Create email for each employee recipient
                for recipient in recipients:
                    # Create email for sender (sent folder)
                    email = Email.objects.create(
                        sender=request.user,
                        recipient=recipient,
                        subject=subject,
                        body=body,
                        folder=folder,
                    )
                    created_emails.append(email.id)

                    # If not draft, also create copy for recipient (inbox) and send real email
                    if not is_draft:
                        Email.objects.create(
                            sender=request.user,
                            recipient=recipient,
                            subject=subject,
                            body=body,
                            folder=EmailFolder.INBOX,
                        )

                        # Send real email if recipient has email address
                        if recipient.email:
                            success, error = send_real_email(
                                recipient.email,
                                recipient.get_full_name(),
                                subject,
                                body
                            )
                            if success:
                                sent_real_emails += 1
                            else:
                                failed_real_emails += 1

                # Create email for each patient recipient
                for patient in patient_recipients:
                    patient_name = f"{patient.first_name} {patient.last_name}".strip()
                    email = Email.objects.create(
                        sender=request.user,
                        patient_recipient=patient,
                        recipient_email=patient.email,
                        recipient_name=patient_name,
                        subject=subject,
                        body=body,
                        folder=folder,
                    )
                    created_emails.append(email.id)

                    # Send real email to patient if not draft
                    if not is_draft and patient.email:
                        success, error = send_real_email(
                            patient.email,
                            patient_name,
                            subject,
                            body
                        )
                        if success:
                            sent_real_emails += 1
                        else:
                            failed_real_emails += 1

            # Build response message
            if is_draft:
                message = 'Borrador guardado'
            elif sent_real_emails > 0:
                if failed_real_emails > 0:
                    message = f'Email enviado a {sent_real_emails} destinatarios ({failed_real_emails} fallaron)'
                else:
                    message = f'Email enviado correctamente a {sent_real_emails} destinatarios' if sent_real_emails > 1 else 'Email enviado correctamente'
            else:
                message = f'Mensaje guardado (SMTP no configurado - {total_recipients} destinatarios internos)'

            return JsonResponse({
                'ids': created_emails,
                'message': message,
                'count': total_recipients,
                'sent_real': sent_real_emails,
                'failed_real': failed_real_emails
            }, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET", "PUT", "DELETE"])
def api_email_detail(request, pk):
    """Get, update or delete an email."""
    from ui.models import Email, EmailFolder

    try:
        email = Email.objects.get(pk=pk)
        if email.recipient != request.user and email.sender != request.user:
            return JsonResponse({'error': 'No tienes permiso'}, status=403)
    except Email.DoesNotExist:
        return JsonResponse({'error': 'Email no encontrado'}, status=404)

    if request.method == "GET":
        # Mark as read
        if not email.is_read and email.recipient == request.user:
            email.is_read = True
            email.save()

        return JsonResponse({
            'id': email.id,
            'sender_name': email.sender.get_full_name() if email.sender else "",
            'sender_email': email.sender.email if email.sender else "",
            'recipient_email': email.recipient.email if email.recipient else "",
            'subject': email.subject,
            'body': email.body,
            'is_read': email.is_read,
            'is_starred': email.is_starred,
            'is_important': email.is_important,
            'folder': email.folder,
            'created_at': email.created_at.isoformat(),
        })

    elif request.method == "PUT":
        data = json.loads(request.body)

        if 'is_starred' in data:
            email.is_starred = data['is_starred']
        if 'is_important' in data:
            email.is_important = data['is_important']
        if 'is_read' in data:
            email.is_read = data['is_read']
        if 'folder' in data:
            email.folder = data['folder']

        email.save()
        return JsonResponse({'message': 'Email actualizado'})

    elif request.method == "DELETE":
        if email.folder == EmailFolder.BIN:
            email.delete()
        else:
            email.folder = EmailFolder.BIN
            email.save()
        return JsonResponse({'message': 'Email eliminado'})


@login_required(login_url="/")
@require_http_methods(["GET"])
def api_email_labels(request):
    """Get user's email labels."""
    from ui.models import EmailLabel, EmailLabelType

    # Get custom labels
    custom_labels = EmailLabel.objects.filter(user=request.user)

    # Default labels
    default_labels = [
        {'id': f'type_{t.value}', 'name': t.label, 'color': get_label_color(t.value), 'is_default': True}
        for t in EmailLabelType
    ]

    result = default_labels + [
        {'id': l.id, 'name': l.name, 'color': l.color, 'is_default': False}
        for l in custom_labels
    ]

    return JsonResponse(result, safe=False)


def get_label_color(label_type):
    colors = {
        'PATIENT': '#ef4444',
        'ADMIN': '#3b82f6',
        'LAB': '#22c55e',
        'PHARMACY': '#f59e0b',
        'INSURANCE': '#8b5cf6',
    }
    return colors.get(label_type, '#6b7280')


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_email_config(request):
    """Check or test email configuration."""
    from django.conf import settings

    if request.method == "GET":
        # Return current configuration status (without sensitive data)
        is_configured = bool(settings.EMAIL_HOST_USER)
        return JsonResponse({
            'configured': is_configured,
            'host': settings.EMAIL_HOST if is_configured else None,
            'port': settings.EMAIL_PORT if is_configured else None,
            'use_tls': settings.EMAIL_USE_TLS if is_configured else None,
            'from_email': settings.DEFAULT_FROM_EMAIL if is_configured else None,
        })

    elif request.method == "POST":
        # Test email configuration by sending a test email
        if not request.user.is_superuser:
            return JsonResponse({'error': 'Solo administradores pueden probar la configuración'}, status=403)

        if not settings.EMAIL_HOST_USER:
            return JsonResponse({
                'success': False,
                'error': 'SMTP no configurado. Configura las variables EMAIL_HOST_USER y EMAIL_HOST_PASSWORD en tu archivo .env'
            }, status=400)

        try:
            from django.core.mail import send_mail
            send_mail(
                subject='Prueba de Email - MediCore EMR',
                message='Este es un email de prueba para verificar la configuración SMTP del sistema MediCore EMR.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[request.user.email],
                html_message=f'''
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                    <div style="background: #22c55e; color: white; padding: 20px; text-align: center;">
                        <h2 style="margin: 0;">✓ Configuración SMTP Correcta</h2>
                    </div>
                    <div style="padding: 20px; background: #f9fafb; border: 1px solid #e5e7eb;">
                        <p>Este email confirma que la configuración SMTP está funcionando correctamente.</p>
                        <p><strong>Servidor:</strong> {settings.EMAIL_HOST}:{settings.EMAIL_PORT}</p>
                        <p><strong>TLS:</strong> {'Sí' if settings.EMAIL_USE_TLS else 'No'}</p>
                    </div>
                </div>
                ''',
                fail_silently=False,
            )
            return JsonResponse({
                'success': True,
                'message': f'Email de prueba enviado a {request.user.email}'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=400)


# ============ CHAT VIEWS ============

@login_required(login_url="/")
def admin_chat(request):
    """Chat view."""
    if not request.user.is_staff and not request.user.is_superuser:
        return HttpResponseForbidden("No tienes acceso a esta sección.")

    context = {
        'title': 'Messages',
        'active_nav': 'chat',
    }
    return render(request, "admin/chat/index.html", context)


@login_required(login_url="/")
@require_http_methods(["GET", "POST", "DELETE"])
def api_conversations(request):
    """List, create, and delete conversations."""
    from ui.models import Conversation, ChatMessage

    if request.method == "DELETE":
        try:
            data = json.loads(request.body)
            conversation_id = data.get('id')
            if not conversation_id:
                return JsonResponse({'error': 'ID de conversación requerido'}, status=400)

            conv = Conversation.objects.filter(id=conversation_id, participants=request.user).first()
            if not conv:
                return JsonResponse({'error': 'Conversación no encontrada'}, status=404)

            # Delete messages and conversation
            conv.messages.all().delete()
            conv.delete()

            return JsonResponse({'success': True, 'message': 'Conversación eliminada'})
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)

    if request.method == "GET":
        filter_type = request.GET.get('filter', 'all')
        search = request.GET.get('search', '')

        conversations = Conversation.objects.filter(participants=request.user)

        if filter_type == 'unread':
            conversations = conversations.filter(
                messages__is_read=False
            ).exclude(messages__sender=request.user).distinct()
        elif filter_type == 'groups':
            conversations = conversations.filter(is_group=True)

        if search:
            conversations = conversations.filter(
                models.Q(name__icontains=search) |
                models.Q(participants__first_name__icontains=search) |
                models.Q(participants__last_name__icontains=search)
            ).distinct()

        from ui.models import ConversationSetting
        _conv_list = list(conversations[:50])
        _settings = {
            s.conversation_id: s for s in ConversationSetting.objects.filter(
                user=request.user, conversation__in=_conv_list)
        }

        result = []
        for conv in _conv_list:
            last_msg = conv.get_last_message()
            other = conv.get_other_participant(request.user)
            _cs = _settings.get(conv.id)

            if conv.is_group:
                name = conv.name or "Group"
                initials = name[:2].upper()
            else:
                name = other.get_full_name() if other else "Unknown"
                initials = (other.first_name[:1] + other.last_name[:1]).upper() if other else "?"

            result.append({
                'id': conv.id,
                'name': name,
                'initials': initials,
                'is_group': conv.is_group,
                'last_message': last_msg.content[:50] if last_msg else "",
                'last_message_time': last_msg.created_at.isoformat() if last_msg else None,
                'unread_count': conv.get_unread_count(request.user),
                'is_online': getattr(other, 'is_online', False) if other else False,
                'muted': bool(_cs and _cs.muted),
                'blocked': bool(_cs and _cs.blocked),
            })

        # Sort by last message time
        result.sort(key=lambda x: x['last_message_time'] or '', reverse=True)
        return JsonResponse(result, safe=False)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            participant_id = data.get('participant_id')
            is_group = data.get('is_group', False)
            name = data.get('name', '')

            from users.models import User

            if is_group:
                participant_ids = data.get('participant_ids', [])
                conv = Conversation.objects.create(name=name, is_group=True)
                conv.participants.add(request.user)
                for pid in participant_ids:
                    try:
                        user = User.objects.get(id=pid)
                        conv.participants.add(user)
                    except User.DoesNotExist:
                        pass
            else:
                # Check if conversation already exists
                try:
                    other_user = User.objects.get(id=participant_id)
                except User.DoesNotExist:
                    return JsonResponse({'error': 'Usuario no encontrado'}, status=400)

                existing = Conversation.objects.filter(
                    is_group=False,
                    participants=request.user
                ).filter(participants=other_user).first()

                if existing:
                    return JsonResponse({'id': existing.id, 'message': 'Conversación existente'})

                conv = Conversation.objects.create(is_group=False)
                conv.participants.add(request.user, other_user)

            return JsonResponse({'id': conv.id, 'message': 'Conversación creada'}, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_conversation_action(request, pk):
    """Acciones sobre una conversacion: silenciar, bloquear, borrar mensajes."""
    from ui.models import Conversation, ConversationSetting

    conv = Conversation.objects.filter(pk=pk, participants=request.user).first()
    if not conv:
        return JsonResponse({'error': 'Conversación no encontrada'}, status=404)

    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}
    action = data.get('action', '')

    if action == 'clear':
        # Borrar todos los mensajes (la conversacion se mantiene)
        conv.messages.all().delete()
        return JsonResponse({'success': True, 'action': 'clear'})

    if action in ('mute', 'block'):
        setting, _ = ConversationSetting.objects.get_or_create(
            user=request.user, conversation=conv)
        if action == 'mute':
            setting.muted = not setting.muted
            setting.save(update_fields=['muted', 'updated_at'])
            return JsonResponse({'success': True, 'action': 'mute', 'muted': setting.muted})
        else:
            setting.blocked = not setting.blocked
            setting.save(update_fields=['blocked', 'updated_at'])
            return JsonResponse({'success': True, 'action': 'block', 'blocked': setting.blocked})

    return JsonResponse({'error': 'Acción no válida'}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def api_conversation_messages(request, pk):
    """Get or send messages in a conversation."""
    from ui.models import Conversation, ChatMessage

    try:
        conv = Conversation.objects.get(pk=pk, participants=request.user)
    except Conversation.DoesNotExist:
        return JsonResponse({'error': 'Conversación no encontrada'}, status=404)

    if request.method == "GET":
        # Mark messages as read
        conv.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)

        messages = conv.messages.select_related('sender').all()

        # Get other participant info for header
        other = conv.get_other_participant(request.user)

        result = {
            'conversation': {
                'id': conv.id,
                'name': conv.name if conv.is_group else (other.get_full_name() if other else "Unknown"),
                'is_group': conv.is_group,
                'is_online': getattr(other, 'is_online', False) if other else False,
                'role': getattr(other, 'role', '') if other else '',
            },
            'messages': [
                {
                    'id': msg.id,
                    'sender_id': msg.sender.id if msg.sender else None,
                    'sender_name': msg.sender.get_full_name() if msg.sender else "",
                    'sender_initials': (msg.sender.first_name[:1] + msg.sender.last_name[:1]).upper() if msg.sender else "?",
                    'content': msg.content,
                    'message_type': msg.message_type,
                    'attachment_url': msg.attachment.url if msg.attachment else None,
                    'attachment_name': msg.attachment_name,
                    'is_mine': msg.sender == request.user,
                    'is_read': msg.is_read,
                    'created_at': msg.created_at.isoformat(),
                }
                for msg in messages
            ]
        }
        return JsonResponse(result)

    elif request.method == "POST":
        # No se puede enviar si el usuario bloqueo la conversacion
        from ui.models import ConversationSetting as _CS
        if _CS.objects.filter(user=request.user, conversation=conv, blocked=True).exists():
            return JsonResponse({'error': 'Has bloqueado esta conversación. Desbloquéala para enviar mensajes.'}, status=403)
        try:
            # Check if it's a file upload (multipart) or JSON
            if request.content_type and 'multipart' in request.content_type:
                content = request.POST.get('content', '').strip()
                message_type = request.POST.get('message_type', 'text')
                attachment = request.FILES.get('attachment')

                if not content and not attachment:
                    return JsonResponse({'error': 'El mensaje o archivo es requerido'}, status=400)

                msg = ChatMessage.objects.create(
                    conversation=conv,
                    sender=request.user,
                    content=content,
                    message_type=message_type,
                    attachment=attachment,
                    attachment_name=attachment.name if attachment else '',
                )
            else:
                data = json.loads(request.body)
                content = data.get('content', '').strip()

                if not content:
                    return JsonResponse({'error': 'El mensaje no puede estar vacío'}, status=400)

                msg = ChatMessage.objects.create(
                    conversation=conv,
                    sender=request.user,
                    content=content,
                )

            # Update conversation timestamp
            conv.save()

            # Create notification for other participants
            from ui.models import Notification, NotificationType
            recipients = conv.participants.exclude(id=request.user.id)
            sender_name = request.user.get_full_name() or request.user.username

            # Determine notification content based on message type
            if msg.message_type == 'audio':
                notif_message = f"{sender_name} te envió un mensaje de voz"
            elif msg.message_type in ['image', 'file']:
                notif_message = f"{sender_name} te envió un archivo"
            else:
                # Truncate content for notification
                preview = msg.content[:50] + "..." if len(msg.content) > 50 else msg.content
                notif_message = f"{sender_name}: {preview}"

            for recipient in recipients:
                # Determine correct link based on recipient role
                if recipient.is_staff or recipient.is_superuser:
                    chat_link = f"/admin/chat/?conv={conv.id}"
                elif hasattr(recipient, 'role') and recipient.role == 'doctor':
                    chat_link = f"/doctor/chat/?conv={conv.id}"
                elif hasattr(recipient, 'role') and recipient.role == 'nurse':
                    chat_link = f"/nurse/chat/?conv={conv.id}"
                else:
                    chat_link = f"/chat/?conv={conv.id}"

                Notification.objects.create(
                    user=recipient,
                    title="Nuevo mensaje",
                    message=notif_message,
                    notification_type=NotificationType.MESSAGE,
                    icon="message-circle",
                    link=chat_link
                )

            return JsonResponse({
                'id': msg.id,
                'content': msg.content,
                'message_type': msg.message_type,
                'attachment_url': msg.attachment.url if msg.attachment else None,
                'attachment_name': msg.attachment_name,
                'created_at': msg.created_at.isoformat(),
            }, status=201)
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url="/")
@require_http_methods(["GET"])
def api_users_search(request):
    """Search users for new conversation or email."""
    from users.models import User

    search = request.GET.get('search', '')
    if len(search) < 2:
        return JsonResponse([], safe=False)

    users = User.objects.filter(
        models.Q(email__icontains=search) |
        models.Q(first_name__icontains=search) |
        models.Q(last_name__icontains=search)
    ).exclude(id=request.user.id)[:10]

    result = [
        {
            'id': u.id,
            'name': u.get_full_name(),
            'email': u.email,
            'role': getattr(u, 'role', ''),
        }
        for u in users
    ]
    return JsonResponse(result, safe=False)


@nurse_required
@require_http_methods(["POST"])
def api_care_plans(request):
    """Create a new care plan for a patient."""
    import json
    from patients.models import CarePlan, Patient, NursePatientAssignment
    from datetime import datetime

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    patient_id = data.get('patient_id')
    title = data.get('title', '').strip()
    description = data.get('description', '').strip()
    priority = data.get('priority', 'medium')
    scheduled_time_str = data.get('scheduled_time', '')

    if not patient_id:
        return JsonResponse({'success': False, 'error': 'Seleccione un paciente'}, status=400)
    if not title:
        return JsonResponse({'success': False, 'error': 'Ingrese un titulo'}, status=400)

    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

    # Una enfermera normal solo puede crear planes para pacientes asignados.
    is_assigned = NursePatientAssignment.objects.filter(
        nurse=request.user,
        patient=patient,
        is_active=True
    ).exists()

    allowed = is_assigned

    # La enfermera jefe (supervisora) NO necesita tener al paciente asignado:
    # puede crear planes para cualquier paciente hospitalizado de su mismo
    # departamento (y piso, si tiene turno de piso asignado).
    if not allowed:
        from staff.models import MedicalStaff
        from rooms.models import RoomAllotment, AllotmentStatus
        try:
            staff_profile = MedicalStaff.objects.select_related(
                'job_position', 'job_position__unit'
            ).get(user=request.user)
        except MedicalStaff.DoesNotExist:
            staff_profile = None

        is_supervisor = bool(
            staff_profile and staff_profile.job_position
            and staff_profile.job_position.is_supervisor
        )

        if is_supervisor:
            jp = staff_profile.job_position
            # Departamentos a los que pertenece la jefe
            nurse_dept_ids = set()
            if jp.department_id:
                nurse_dept_ids.add(jp.department_id)
            if jp.unit_id and jp.unit and jp.unit.department_id:
                nurse_dept_ids.add(jp.unit.department_id)
            # Piso de la jefe (definido en su cargo)
            nurse_floor = jp.floor

            # Asignacion activa del paciente (debe estar hospitalizado)
            allot = RoomAllotment.objects.filter(
                patient=patient, status=AllotmentStatus.ACTIVE
            ).select_related('room').first()

            if allot:
                dept_ok = allot.department_id in nurse_dept_ids if nurse_dept_ids else False
                # El piso solo se exige si el cargo de la jefe tiene piso definido
                floor_ok = True
                if nurse_floor is not None:
                    floor_ok = bool(allot.room_id) and allot.room.floor == nurse_floor
                if dept_ok and floor_ok:
                    allowed = True

    if not allowed:
        return JsonResponse({
            'success': False,
            'error': 'Solo puede crear planes para pacientes asignados, o para pacientes '
                     'hospitalizados de su mismo piso y departamento (enfermera jefe).'
        }, status=403)

    # Parse scheduled time if provided
    scheduled_time = None
    if scheduled_time_str:
        try:
            scheduled_time = datetime.strptime(scheduled_time_str, '%H:%M').time()
        except ValueError:
            pass

    care_plan = CarePlan.objects.create(
        patient=patient,
        nurse=request.user,
        title=title,
        description=description,
        priority=priority,
        scheduled_time=scheduled_time
    )

    return JsonResponse({
        'success': True,
        'care_plan': {
            'id': care_plan.id,
            'title': care_plan.title,
            'description': care_plan.description,
            'priority': care_plan.priority,
            'scheduled_time': care_plan.scheduled_time.strftime('%H:%M') if care_plan.scheduled_time else None
        }
    })


@nurse_required
@require_http_methods(["POST"])
def api_care_plan_complete(request, pk):
    """Toggle care plan completion status. Only assigned nurses can complete."""
    import json
    from patients.models import CarePlan, NursePatientAssignment
    from django.utils import timezone

    try:
        care_plan = CarePlan.objects.select_related('patient').get(pk=pk)
    except CarePlan.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Plan de cuidado no encontrado'}, status=404)

    # Check if nurse is assigned to this patient
    is_assigned = NursePatientAssignment.objects.filter(
        nurse=request.user,
        patient=care_plan.patient,
        is_active=True
    ).exists()

    if not is_assigned:
        return JsonResponse({
            'success': False,
            'error': 'Solo las enfermeras asignadas a este paciente pueden marcar planes como completados'
        }, status=403)

    try:
        data = json.loads(request.body)
        is_completed = data.get('is_completed', False)
    except json.JSONDecodeError:
        is_completed = not care_plan.is_completed

    if is_completed:
        care_plan.is_completed = True
        care_plan.completed_at = timezone.now()
        care_plan.completed_by = request.user
    else:
        # Solo se puede DESMARCAR lo que uno mismo marco y durante el turno actual.
        # No se puede quitar el check que otra enfermera dio (ni de turnos pasados).
        if care_plan.is_completed:
            if care_plan.completed_by_id and care_plan.completed_by_id != request.user.id:
                return JsonResponse({
                    'success': False,
                    'error': 'No puedes quitar un check marcado por otra enfermera.'
                }, status=403)
            now = timezone.now()
            from datetime import timedelta
            h = now.hour
            if 6 <= h < 14:
                shift_start = now.replace(hour=6, minute=0, second=0, microsecond=0)
            elif 14 <= h < 22:
                shift_start = now.replace(hour=14, minute=0, second=0, microsecond=0)
            elif h >= 22:
                shift_start = now.replace(hour=22, minute=0, second=0, microsecond=0)
            else:  # 0-6: turno noche iniciado el dia anterior a las 22
                shift_start = (now - timedelta(days=1)).replace(hour=22, minute=0, second=0, microsecond=0)
            if not care_plan.completed_at or care_plan.completed_at < shift_start:
                return JsonResponse({
                    'success': False,
                    'error': 'Solo puedes quitar checks que marcaste en tu turno actual.'
                }, status=403)
        care_plan.is_completed = False
        care_plan.completed_at = None
        care_plan.completed_by = None

    care_plan.save()

    return JsonResponse({
        'success': True,
        'is_completed': care_plan.is_completed,
        'completed_at': care_plan.completed_at.isoformat() if care_plan.completed_at else None
    })


# =============================================================================
# CUIDADOS DE ENFERMERIA: cambios de posicion y checklist de cuidados
# =============================================================================

@nurse_required
@require_http_methods(["GET", "POST"])
def api_position_changes(request):
    """Listar (por paciente) o registrar un cambio de posicion del paciente."""
    import json
    from patients.models import PositionChange, Patient
    from django.utils import timezone

    if request.method == "GET":
        patient_id = request.GET.get('patient_id')
        qs = PositionChange.objects.select_related('nurse', 'patient')
        if patient_id:
            qs = qs.filter(patient_id=patient_id)
        items = []
        for pc in qs[:100]:
            items.append({
                'id': pc.id,
                'position': pc.position,
                'position_display': pc.get_position_display(),
                'skin_condition': pc.skin_condition,
                'skin_display': pc.get_skin_condition_display(),
                'observations': pc.observations,
                'changed_at': _fmt_dt(pc.changed_at),
                'nurse': (pc.nurse.get_full_name() or pc.nurse.username) if pc.nurse else '--',
            })
        return JsonResponse({'success': True, 'items': items})

    # POST: crear
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    patient_id = data.get('patient_id')
    position = data.get('position')
    if not patient_id or not position:
        return JsonResponse({'success': False, 'error': 'Paciente y posicion son requeridos'}, status=400)

    valid_positions = [c[0] for c in PositionChange.POSITION_CHOICES]
    if position not in valid_positions:
        return JsonResponse({'success': False, 'error': 'Posicion invalida'}, status=400)

    try:
        patient = Patient.objects.get(pk=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

    changed_at = timezone.now()
    changed_at_str = data.get('changed_at')
    if changed_at_str:
        from django.utils.dateparse import parse_datetime
        parsed = parse_datetime(changed_at_str)
        if parsed:
            changed_at = parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed)

    pc = PositionChange.objects.create(
        patient=patient,
        nurse=request.user,
        position=position,
        skin_condition=data.get('skin_condition') or 'integra',
        observations=data.get('observations', '').strip(),
        changed_at=changed_at,
    )
    return JsonResponse({'success': True, 'id': pc.id})


@nurse_required
@require_http_methods(["GET", "POST"])
def api_care_checklist(request):
    """Listar (por paciente) o crear un item del checklist de cuidados."""
    import json
    from patients.models import CareChecklistItem, Patient
    from django.utils import timezone

    if request.method == "GET":
        patient_id = request.GET.get('patient_id')
        qs = CareChecklistItem.objects.select_related('nurse', 'done_by', 'patient')
        if patient_id:
            qs = qs.filter(patient_id=patient_id)
        items = []
        for it in qs[:200]:
            items.append({
                'id': it.id,
                'category': it.category,
                'category_display': it.get_category_display(),
                'task': it.task,
                'is_done': it.is_done,
                'done_at': _fmt_dt(it.done_at) or None,
                'done_by': (it.done_by.get_full_name() or it.done_by.username) if it.done_by else None,
                'shift_date': it.shift_date.strftime('%d/%m/%Y') if it.shift_date else '',
            })
        return JsonResponse({'success': True, 'items': items})

    # POST: crear
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    patient_id = data.get('patient_id')
    task = (data.get('task') or '').strip()
    if not patient_id or not task:
        return JsonResponse({'success': False, 'error': 'Paciente y tarea son requeridos'}, status=400)

    try:
        patient = Patient.objects.get(pk=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

    valid_cats = [c[0] for c in CareChecklistItem.CATEGORY_CHOICES]
    category = data.get('category') or 'otro'
    if category not in valid_cats:
        category = 'otro'

    it = CareChecklistItem.objects.create(
        patient=patient,
        nurse=request.user,
        category=category,
        task=task,
    )
    return JsonResponse({'success': True, 'id': it.id})


@nurse_required
@require_http_methods(["POST", "DELETE"])
def api_care_checklist_item(request, pk):
    """Marcar/desmarcar (POST) o eliminar (DELETE) un item del checklist."""
    import json
    from patients.models import CareChecklistItem
    from django.utils import timezone

    try:
        it = CareChecklistItem.objects.get(pk=pk)
    except CareChecklistItem.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Item no encontrado'}, status=404)

    if request.method == "DELETE":
        it.delete()
        return JsonResponse({'success': True, 'deleted': True})

    # POST: toggle
    try:
        data = json.loads(request.body)
        is_done = data.get('is_done')
    except json.JSONDecodeError:
        is_done = None
    if is_done is None:
        is_done = not it.is_done

    if is_done:
        it.is_done = True
        it.done_at = timezone.now()
        it.done_by = request.user
    else:
        it.is_done = False
        it.done_at = None
        it.done_by = None
    it.save()
    return JsonResponse({'success': True, 'is_done': it.is_done})


@nurse_required
@require_http_methods(["GET", "POST"])
def api_nurse_tasks(request):
    """List or create nurse tasks."""
    import json
    from patients.models import NurseTask
    from staff.models import MedicalStaff

    if request.method == "GET":
        # Get tasks assigned to current user or created by current user
        tasks = NurseTask.objects.filter(
            assigned_to=request.user
        ).select_related('assigned_to', 'created_by', 'patient').order_by('-priority', 'due_date', '-created_at')

        tasks_data = []
        for task in tasks:
            tasks_data.append({
                'id': task.id,
                'title': task.title,
                'description': task.description,
                'status': task.status,
                'status_display': task.get_status_display(),
                'priority': task.priority,
                'priority_display': task.get_priority_display(),
                'due_date': task.due_date.isoformat() if task.due_date else None,
                'assigned_to_name': task.assigned_to.get_full_name() or task.assigned_to.username,
                'created_by_name': (task.created_by.get_full_name() or task.created_by.username) if task.created_by else 'Sistema',
                'patient_name': f"{task.patient.first_name} {task.patient.last_name}" if task.patient else None,
                'patient_id': task.patient_id,
                'created_at': task.created_at.isoformat(),
            })

        return JsonResponse({'success': True, 'tasks': tasks_data})

    # POST - Create new task
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    title = data.get('title', '').strip()
    description = data.get('description', '').strip()
    status = data.get('status', 'todo')
    priority = data.get('priority', 'medium')
    due_date_str = data.get('due_date', '')
    assigned_to_id = data.get('assigned_to_id')
    patient_id = data.get('patient_id')

    if not title:
        return JsonResponse({'success': False, 'error': 'El titulo es requerido'}, status=400)

    # Check if user is supervisor to assign to others
    is_supervisor = False
    try:
        staff_profile = MedicalStaff.objects.select_related('job_position').get(user=request.user)
        if staff_profile.job_position and staff_profile.job_position.is_supervisor:
            is_supervisor = True
    except MedicalStaff.DoesNotExist:
        pass

    # If not supervisor, can only assign to self
    if assigned_to_id and not is_supervisor:
        assigned_to_id = request.user.id

    # Default to self if no assignee specified
    if not assigned_to_id:
        assigned_to_id = request.user.id

    # Parse due date
    due_date = None
    if due_date_str:
        from datetime import datetime
        try:
            due_date = datetime.strptime(due_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass

    # Get assigned user
    from users.models import User
    try:
        assigned_to = User.objects.get(id=assigned_to_id)
    except User.DoesNotExist:
        assigned_to = request.user

    # Get patient if specified
    patient = None
    if patient_id:
        from patients.models import Patient
        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            pass

    task = NurseTask.objects.create(
        title=title,
        description=description,
        status=status,
        priority=priority,
        due_date=due_date,
        assigned_to=assigned_to,
        created_by=request.user,
        patient=patient
    )

    return JsonResponse({
        'success': True,
        'task': {
            'id': task.id,
            'title': task.title,
            'status': task.status,
            'priority': task.priority
        }
    })


@nurse_required
@require_http_methods(["GET", "PUT", "DELETE"])
def api_nurse_task_detail(request, pk):
    """Get, update or delete a nurse task."""
    import json
    from patients.models import NurseTask
    from staff.models import MedicalStaff
    from django.utils import timezone

    try:
        task = NurseTask.objects.get(pk=pk)
    except NurseTask.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Tarea no encontrada'}, status=404)

    # Check if user is supervisor
    is_supervisor = False
    try:
        staff_profile = MedicalStaff.objects.select_related('job_position').get(user=request.user)
        if staff_profile.job_position and staff_profile.job_position.is_supervisor:
            is_supervisor = True
    except MedicalStaff.DoesNotExist:
        pass

    # Only allow access if assigned to, created by, or is supervisor
    if task.assigned_to_id != request.user.id and task.created_by_id != request.user.id and not is_supervisor:
        return JsonResponse({'success': False, 'error': 'No tiene permiso para modificar esta tarea'}, status=403)

    if request.method == "GET":
        return JsonResponse({
            'success': True,
            'task': {
                'id': task.id,
                'title': task.title,
                'description': task.description,
                'status': task.status,
                'priority': task.priority,
                'due_date': task.due_date.isoformat() if task.due_date else None,
                'assigned_to_id': task.assigned_to_id,
                'patient_id': task.patient_id,
            }
        })

    if request.method == "PUT":
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

        # Update fields if provided
        if 'title' in data:
            task.title = data['title'].strip()
        if 'description' in data:
            task.description = data['description'].strip()
        if 'status' in data:
            old_status = task.status
            task.status = data['status']
            # Track completion
            if data['status'] == 'completed' and old_status != 'completed':
                task.completed_at = timezone.now()
            elif data['status'] != 'completed':
                task.completed_at = None
        if 'priority' in data:
            task.priority = data['priority']
        if 'due_date' in data:
            from datetime import datetime
            if data['due_date']:
                try:
                    task.due_date = datetime.strptime(data['due_date'], '%Y-%m-%d').date()
                except ValueError:
                    pass
            else:
                task.due_date = None

        task.save()

        return JsonResponse({
            'success': True,
            'message': 'Tarea actualizada',
            'task': {
                'id': task.id,
                'status': task.status,
                'completed_at': task.completed_at.isoformat() if task.completed_at else None
            }
        })

    # DELETE
    task.delete()
    return JsonResponse({'success': True, 'message': 'Tarea eliminada'})


@nurse_required
@require_http_methods(["GET", "POST"])
def api_nursing_notes(request):
    """List or create nursing notes."""
    import json
    from patients.models import NursingNote, Patient, NursePatientAssignment

    if request.method == "GET":
        # Listar notas de un paciente
        patient_id = request.GET.get('patient_id')
        if not patient_id:
            return JsonResponse({'success': False, 'error': 'ID de paciente requerido'}, status=400)

        try:
            patient = Patient.objects.get(id=patient_id)
        except Patient.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

        notes = NursingNote.objects.filter(patient=patient).select_related('nurse').order_by('-created_at')

        notes_data = []
        for note in notes:
            nurse_name = "Desconocido"
            if note.nurse:
                nurse_name = f"{note.nurse.first_name} {note.nurse.last_name}"

            notes_data.append({
                'id': note.id,
                'note_type': note.note_type,
                'content': note.content,
                'nurse_name': nurse_name,
                'created_at': note.created_at.isoformat()
            })

        return JsonResponse({
            'success': True,
            'notes': notes_data,
            'patient_name': f"{patient.first_name} {patient.last_name}"
        })

    # POST - Crear nueva nota
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    patient_id = data.get('patient_id')
    note_type = data.get('note_type', 'evolucion')
    content = data.get('content', '').strip()

    if not patient_id:
        return JsonResponse({'success': False, 'error': 'ID de paciente requerido'}, status=400)
    if not content:
        return JsonResponse({'success': False, 'error': 'Contenido requerido'}, status=400)

    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

    # Verify nurse is assigned to this patient (via direct assignment or UnitPost)
    is_assigned = NursePatientAssignment.objects.filter(
        nurse=request.user,
        patient=patient,
        is_active=True
    ).exists()

    if not is_assigned:
        # Also check UnitPost assignments (e.g., URPA recovery posts)
        from departments.models import UnitPost
        from staff.models import MedicalStaff
        try:
            nurse_staff = MedicalStaff.objects.get(user=request.user)
            is_assigned = UnitPost.objects.filter(
                assigned_nurse=nurse_staff,
                current_patient=patient
            ).exists()
        except MedicalStaff.DoesNotExist:
            pass

    if not is_assigned:
        return JsonResponse({
            'success': False,
            'error': 'Solo puede crear notas para pacientes asignados'
        }, status=403)

    note = NursingNote.objects.create(
        patient=patient,
        nurse=request.user,
        note_type=note_type,
        content=content
    )

    return JsonResponse({
        'success': True,
        'note': {
            'id': note.id,
            'patient_name': f"{patient.first_name} {patient.last_name}",
            'note_type': note.note_type,
            'content': note.content,
            'created_at': note.created_at.isoformat()
        }
    })


@nurse_required
@require_http_methods(["GET", "PUT", "DELETE"])
def api_nursing_note_detail(request, pk):
    """Get, update or delete a nursing note (only by author within same shift)."""
    import json
    from patients.models import NursingNote
    from django.utils import timezone
    from datetime import timedelta

    try:
        note = NursingNote.objects.get(pk=pk)
    except NursingNote.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Nota no encontrada'}, status=404)

    # Verificar que es el autor de la nota
    if note.nurse_id != request.user.id:
        return JsonResponse({
            'success': False,
            'error': 'Solo el autor puede modificar esta nota'
        }, status=403)

    # Verificar que la nota fue creada en el mismo turno (dentro de las ultimas 12 horas)
    now = timezone.now()
    hours_since_creation = (now - note.created_at).total_seconds() / 3600
    if hours_since_creation > 12:
        return JsonResponse({
            'success': False,
            'error': 'Solo puede modificar notas creadas durante su turno actual (maximo 12 horas)'
        }, status=403)

    if request.method == "GET":
        # Obtener detalle de la nota
        return JsonResponse({
            'success': True,
            'note': {
                'id': note.id,
                'patient_id': note.patient_id,
                'note_type': note.note_type,
                'content': note.content,
                'created_at': note.created_at.isoformat(),
                'can_edit': True
            }
        })

    if request.method == "PUT":
        # Actualizar nota
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

        note_type = data.get('note_type', note.note_type)
        content = data.get('content', '').strip()

        if not content:
            return JsonResponse({'success': False, 'error': 'El contenido es requerido'}, status=400)

        note.note_type = note_type
        note.content = content
        note.save()

        return JsonResponse({
            'success': True,
            'message': 'Nota actualizada correctamente',
            'note': {
                'id': note.id,
                'note_type': note.note_type,
                'content': note.content
            }
        })

    # DELETE
    note.delete()
    return JsonResponse({'success': True, 'message': 'Nota eliminada correctamente'})


@login_required(login_url="/")
@require_http_methods(["GET"])
def api_email_recipients(request):
    """Get available email recipients: employees, patients, and departments."""
    from users.models import User
    from departments.models import Department
    from staff.models import MedicalStaff
    from patients.models import Patient

    # Get all active employees (MedicalStaff with users)
    employees = MedicalStaff.objects.filter(
        is_active=True,
        user__isnull=False,
        user__is_active=True
    ).exclude(user_id=request.user.id).select_related('user', 'job_position', 'job_position__department').order_by('first_name', 'last_name')

    employees_list = [
        {
            'id': e.user.id,
            'type': 'employee',
            'name': f"{e.first_name} {e.last_name}".strip() or e.user.get_full_name() or e.user.username,
            'email': e.institutional_email or e.user.email,
            'role': e.job_title or e.staff_type,
            'department': e.job_position.department.name if e.job_position and e.job_position.department else '',
        }
        for e in employees
    ]

    # Get all active patients with email
    patients = Patient.objects.filter(is_active=True).exclude(email='').order_by('first_name', 'last_name')

    patients_list = [
        {
            'id': p.id,
            'type': 'patient',
            'name': f"{p.first_name} {p.last_name}".strip(),
            'email': p.email,
            'document': p.identity_document,
        }
        for p in patients
    ]

    # Get all active departments
    departments = Department.objects.filter(is_active=True).order_by('name')

    departments_list = [
        {
            'id': d.id,
            'type': 'department',
            'name': d.name,
            'code': d.code,
        }
        for d in departments
    ]

    return JsonResponse({
        'employees': employees_list,
        'patients': patients_list,
        'departments': departments_list,
    })


# ============ DOCTOR PORTAL VIEWS ============

def require_doctor_access(request):
    """Check if user is a doctor and return their profile."""
    from staff.models import MedicalStaff, StaffType
    from users.models import UserRole
    from rooms.models import RoomAllotment

    if not request.user.is_authenticated:
        return None, redirect("/")

    # Check if user has doctor role
    if not request.user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR):
        messages.error(request, "No tienes permiso para acceder al portal médico.")
        return None, redirect("/")

    # Get doctor profile
    try:
        doctor = MedicalStaff.objects.get(user=request.user, staff_type=StaffType.DOCTOR)
    except MedicalStaff.DoesNotExist:
        doctor = None

    # Determine doctor type based on profile and assignments
    is_floor_doctor = False
    has_hospitalized_patients = False
    is_consultation_only = True

    if doctor:
        # Check if doctor is marked as floor doctor in their profile
        is_floor_doctor = doctor.is_floor_doctor

        # Check if doctor is attending doctor for any active hospitalized patient
        has_hospitalized_patients = RoomAllotment.objects.filter(
            attending_doctor=doctor,
            status='ACTIVE'
        ).exists()

        # If is floor doctor OR has hospitalized patients, not consultation only
        is_consultation_only = not (is_floor_doctor or has_hospitalized_patients)

    context = {
        'user': request.user,
        'doctor': doctor,
        'active_nav': 'dashboard',
        # Doctor type flags for navigation visibility
        'has_floor_shift': is_floor_doctor,  # Renamed for template compatibility
        'has_hospitalized_patients': has_hospitalized_patients,
        'is_consultation_only': is_consultation_only,
    }
    return context, None


@login_required(login_url="/")
def doctor_dashboard(request):
    """Doctor dashboard view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'dashboard'
    context['title'] = 'Dashboard'

    # Add dashboard data
    from appointments.models import Appointment
    from datetime import date, timedelta
    from django.utils import timezone

    today = date.today()
    now = timezone.now()
    doctor = context.get('doctor')

    if doctor:
        # Today's appointments list
        today_appointments_list = Appointment.objects.filter(
            doctor=doctor,
            start_at__date=today
        ).select_related('patient').order_by('start_at')[:5]
        context['today_appointments_list'] = today_appointments_list
        context['today_appointments'] = today_appointments_list.count()

        # Upcoming appointments (next 7 days excluding today)
        upcoming_appointments = Appointment.objects.filter(
            doctor=doctor,
            start_at__date__gt=today,
            start_at__date__lte=today + timedelta(days=7)
        ).select_related('patient').order_by('start_at')[:5]
        context['upcoming_appointments'] = upcoming_appointments

        # Total patients assigned to this doctor
        from patients.models import Patient
        total_patients = Patient.objects.filter(primary_doctor=doctor).count()
        context['total_patients'] = total_patients

        # Recent patients (from recent appointments)
        recent_appointments = Appointment.objects.filter(
            doctor=doctor,
            start_at__lt=now
        ).select_related('patient').order_by('-start_at')[:10]
        seen_patients = []
        recent_patients = []
        for apt in recent_appointments:
            if apt.patient and apt.patient.id not in seen_patients:
                seen_patients.append(apt.patient.id)
                recent_patients.append(apt.patient)
                if len(recent_patients) >= 5:
                    break
        context['recent_patients'] = recent_patients

        # My patients (for notes dropdown)
        my_patients = Patient.objects.filter(primary_doctor=doctor).order_by('last_name', 'first_name')[:50]
        context['my_patients'] = my_patients

        # Clinical notes
        try:
            from ui.models import DoctorNote
            recent_notes = DoctorNote.objects.filter(
                doctor=doctor
            ).select_related('patient').order_by('-created_at')[:3]
            context['recent_notes'] = recent_notes

            all_notes = DoctorNote.objects.filter(
                doctor=doctor
            ).select_related('patient').order_by('-created_at')[:10]
            context['all_notes'] = all_notes
        except:
            context['recent_notes'] = []
            context['all_notes'] = []

        # Prescriptions
        try:
            from ui.models import Prescription
            recent_prescriptions = Prescription.objects.filter(
                doctor=doctor
            ).select_related('patient').order_by('-created_at')[:3]
            context['recent_prescriptions'] = recent_prescriptions
        except:
            context['recent_prescriptions'] = []

        # Pending tasks
        try:
            from ui.models import DoctorTask
            pending_tasks_list = DoctorTask.objects.filter(
                doctor=doctor,
                completed=False
            ).order_by('due_date', '-priority')[:5]
            context['pending_tasks_list'] = pending_tasks_list
            context['pending_tasks'] = pending_tasks_list.count()
        except:
            context['pending_tasks_list'] = []
            context['pending_tasks'] = 0

        # Pending reports (placeholder - could be lab results, etc.)
        context['pending_reports'] = 0

    return render(request, "doctor/dashboard.html", context)


@login_required(login_url="/")
def doctor_agenda(request):
    """Doctor agenda/calendar view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'agenda'
    context['title'] = 'Mi Agenda'
    return render(request, "doctor/agenda.html", context)


@login_required(login_url="/")
def doctor_patients(request):
    """Doctor patients list view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'patients'
    context['title'] = 'Mis Pacientes'
    return render(request, "doctor/patients.html", context)


@login_required(login_url="/")
def doctor_patient_detail(request, patient_id):
    """Doctor patient detail view."""
    from appointments.models import Appointment
    from patients.models import Patient
    from ui.models import Prescription

    context, response = require_doctor_access(request)
    if response:
        return response

    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        from django.http import Http404
        raise Http404("Paciente no encontrado")

    doctor = context.get('doctor')

    # Get appointments for this patient
    appointments = Appointment.objects.filter(patient=patient).select_related(
        'doctor', 'doctor__user'
    ).order_by('-start_at')[:10]

    # Get prescriptions for this patient
    prescriptions = Prescription.objects.filter(patient=patient).prefetch_related(
        'medications'
    ).order_by('-date')[:10]

    # Get lab orders for this patient
    from ui.models import LabOrder
    lab_orders = LabOrder.objects.filter(patient=patient).select_related(
        'exam'
    ).order_by('-ordered_at')[:10]

    context['active_nav'] = 'patients'
    context['title'] = f'{patient.first_name} {patient.last_name}'
    context['patient'] = patient
    context['appointments'] = appointments
    context['prescriptions'] = prescriptions
    context['lab_orders'] = lab_orders

    return render(request, "doctor/patient_detail.html", context)


@login_required(login_url="/")
def doctor_consultations(request):
    """Doctor consultations view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'consultations'
    context['title'] = 'Consultas'
    return render(request, "doctor/consultations.html", context)


@login_required(login_url="/")
def doctor_prescriptions(request):
    """Doctor prescriptions view - list all prescriptions."""
    from ui.models import Prescription, WaitingQueueTicket, GeneralSettings
    from rooms.models import RoomAllotment, AllotmentStatus
    from django.db.models import Q

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')
    status_filter = request.GET.get('status', 'all')
    view_mode = request.GET.get('view', 'consultas')  # 'consultas' or 'hospitalizados'
    clinic_settings = GeneralSettings.load()

    # Check if doctor has hospitalized patients (as attending or floor doctor)
    hospitalized_patients = []
    if doctor:
        hospitalized_allotments = RoomAllotment.objects.filter(
            status=AllotmentStatus.ACTIVE
        ).filter(
            Q(attending_doctor=doctor) | Q(floor_doctor=doctor)
        ).select_related('patient', 'room', 'department').order_by('patient__last_name')
        hospitalized_patients = list(hospitalized_allotments)

    # Check for active consultation (regular or emergency)
    active_consultation = None
    if doctor:
        today = timezone.now().date()
        TicketStatus = WaitingQueueTicket.TicketStatus
        active_ticket = WaitingQueueTicket.objects.filter(
            assigned_doctor=doctor,
            date=today,
            status=TicketStatus.IN_CONSULTATION
        ).select_related('patient').first()

        if active_ticket:
            active_consultation = {
                'ticket_id': active_ticket.id,
                'ticket_number': active_ticket.doctor_ticket_number or active_ticket.ticket_number,
                'patient_name': active_ticket.patient.full_name if active_ticket.patient else active_ticket.patient_name,
                'patient_id': active_ticket.patient.id if active_ticket.patient else None,
                'is_emergency': False,
            }
        else:
            # Check for active emergency consultation
            from emergencies.models import EmergencyVisit, EmergencyVisitStatus
            active_emergency = EmergencyVisit.objects.filter(
                attending_doctor=doctor,
                status=EmergencyVisitStatus.IN_CONSULTATION
            ).select_related('patient').first()

            if active_emergency:
                active_consultation = {
                    'ticket_id': active_emergency.id,
                    'ticket_number': f'EMG-{active_emergency.id}',
                    'patient_name': active_emergency.patient.full_name,
                    'patient_id': active_emergency.patient.id,
                    'is_emergency': True,
                }

    # Get prescriptions for this doctor (exclude cancelled by default)
    today = timezone.now().date()
    hospitalized_prescriptions = []
    if doctor:
        # Get consultation (non-hospitalized) prescriptions
        prescriptions = Prescription.objects.filter(
            doctor=doctor,
            is_active=True,
            is_hospitalized=False  # Only consultation prescriptions
        ).select_related(
            'patient', 'doctor'
        ).prefetch_related('medications').order_by('-date', '-created_at')

        # Get hospitalized prescriptions
        hospitalized_prescriptions = Prescription.objects.filter(
            doctor=doctor,
            is_active=True,
            is_hospitalized=True  # Only hospitalized prescriptions
        ).select_related(
            'patient', 'doctor', 'room_allotment', 'room_allotment__room', 'room_allotment__department'
        ).prefetch_related('medications').order_by('-date', '-created_at')

        # Apply status filter (only show cancelled if explicitly requested)
        if status_filter == 'cancelled':
            prescriptions = Prescription.objects.filter(
                doctor=doctor,
                is_active=False,
                is_hospitalized=False
            ).select_related('patient', 'doctor').prefetch_related('medications').order_by('-date', '-created_at')
            hospitalized_prescriptions = Prescription.objects.filter(
                doctor=doctor,
                is_active=False,
                is_hospitalized=True
            ).select_related('patient', 'doctor').prefetch_related('medications').order_by('-date', '-created_at')
    else:
        prescriptions = Prescription.objects.none()
        hospitalized_prescriptions = Prescription.objects.none()

    context.update({
        'active_nav': 'prescriptions',
        'title': 'Prescripciones',
        'prescriptions': prescriptions,
        'hospitalized_prescriptions': hospitalized_prescriptions,
        'status_filter': status_filter,
        'active_consultation': active_consultation,
        'can_create_prescription': active_consultation is not None,
        'has_active_consultation': active_consultation is not None,
        'today_iso': today.strftime('%Y-%m-%d'),
        'clinic_settings': clinic_settings,
        'view_mode': view_mode,
        'hospitalized_patients': hospitalized_patients,
        'has_hospitalized_patients': len(hospitalized_patients) > 0,
    })
    return render(request, "doctor/prescriptions.html", context)


@login_required(login_url="/")
def doctor_prescription_create(request):
    """Create a new prescription. Only allowed during active consultation or for hospitalized patients."""
    from datetime import date
    from django.contrib import messages
    from django.db.models import Q
    from patients.models import Patient
    from rooms.models import RoomAllotment, AllotmentStatus
    from ui.models import (
        Prescription, PrescriptionMedication, PrescriptionTemplate,
        PrescriptionType, PrescriptionFormat, MedicationFrequency,
        MedicationRoute, DurationUnit, WaitingQueueTicket
    )

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')

    # Check for hospitalized patient parameter (for surgeons creating prescriptions)
    # Try GET first, then POST as fallback
    hospitalized_patient_id = request.GET.get('hospitalized_patient') or request.POST.get('hospitalized_patient')
    hospitalized_patient = None
    hospitalized_allotment = None

    if hospitalized_patient_id and doctor:
        # Verify doctor is attending or floor doctor for this patient
        hospitalized_allotment = RoomAllotment.objects.filter(
            patient_id=hospitalized_patient_id,
            status=AllotmentStatus.ACTIVE
        ).filter(
            Q(attending_doctor=doctor) | Q(floor_doctor=doctor)
        ).select_related('patient', 'room', 'department').first()

        if hospitalized_allotment:
            hospitalized_patient = hospitalized_allotment.patient

    # Check for active consultation - prescription creation only allowed during consultation
    from django.utils import timezone
    today = timezone.now().date()
    TicketStatus = WaitingQueueTicket.TicketStatus
    active_consultation = WaitingQueueTicket.objects.filter(
        assigned_doctor=doctor,
        date=today,
        status=TicketStatus.IN_CONSULTATION
    ).select_related('patient').first()

    active_emergency = None
    if not active_consultation:
        # Check for active emergency consultation
        from emergencies.models import EmergencyVisit, EmergencyVisitStatus
        active_emergency = EmergencyVisit.objects.filter(
            attending_doctor=doctor,
            status=EmergencyVisitStatus.IN_CONSULTATION
        ).select_related('patient').first()

    # Allow prescription creation for: active consultation, active emergency, OR hospitalized patient
    if not active_consultation and not active_emergency and not hospitalized_patient:
        messages.error(request, 'Solo puede crear recetas durante una consulta activa o para pacientes hospitalizados.')
        return redirect('doctor-prescriptions')

    if request.method == 'POST':
        try:
            patient_id = request.POST.get('patient_id')
            patient = Patient.objects.get(id=patient_id)

            # Obtener el medical_record de la consulta activa si existe
            medical_record = None
            if active_consultation:
                medical_record = getattr(active_consultation, 'medical_record', None)

            # Create prescription
            prescription = Prescription.objects.create(
                patient=patient,
                doctor=doctor,
                date=request.POST.get('date', date.today()),
                prescription_type=request.POST.get('prescription_type', PrescriptionType.STANDARD),
                diagnosis=request.POST.get('diagnosis', ''),
                notes_for_pharmacist=request.POST.get('notes_for_pharmacist', ''),
                prescription_format=request.POST.get('prescription_format', PrescriptionFormat.ELECTRONIC),
                notify_patient=request.POST.get('notify_patient') == 'on',
                is_urgent=request.POST.get('is_urgent') == 'on',
                medical_record=medical_record,
                is_hospitalized=hospitalized_patient is not None,
                room_allotment=hospitalized_allotment,
            )

            # Add medications
            med_index = 1
            while f'med_name_{med_index}' in request.POST:
                med_name = request.POST.get(f'med_name_{med_index}')
                if med_name and med_name.strip():
                    allow_refills = request.POST.get(f'med_allow_refills_{med_index}') == 'on'
                    # Handle empty select values - use defaults if empty
                    dosage = request.POST.get(f'med_dosage_{med_index}', '') or 'No especificada'
                    route = request.POST.get(f'med_route_{med_index}', '') or MedicationRoute.ORAL
                    frequency = request.POST.get(f'med_frequency_{med_index}', '') or MedicationFrequency.ONCE_DAILY
                    duration_value = request.POST.get(f'med_duration_{med_index}', '')
                    duration_value = int(duration_value) if duration_value else 7
                    duration_unit = request.POST.get(f'med_duration_unit_{med_index}', '') or DurationUnit.DAYS

                    PrescriptionMedication.objects.create(
                        prescription=prescription,
                        name=med_name.strip(),
                        dosage=dosage,
                        route=route,
                        frequency=frequency,
                        duration_value=duration_value,
                        duration_unit=duration_unit,
                        special_instructions=request.POST.get(f'med_instructions_{med_index}', ''),
                        allow_refills=allow_refills,
                        refills_allowed=int(request.POST.get(f'med_refills_{med_index}', 0)) if allow_refills else 0,
                        order=med_index,
                    )
                med_index += 1

            # Save as template if requested
            if request.POST.get('save_as_template') == 'on':
                template_name = request.POST.get('template_name', f'Plantilla {prescription.prescription_number}')
                from ui.models import PrescriptionTemplateMedication
                template = PrescriptionTemplate.objects.create(
                    name=template_name,
                    doctor=doctor,
                    diagnosis=prescription.diagnosis,
                    notes_for_pharmacist=prescription.notes_for_pharmacist,
                )
                for med in prescription.medications.all():
                    PrescriptionTemplateMedication.objects.create(
                        template=template,
                        name=med.name,
                        dosage=med.dosage,
                        route=med.route,
                        frequency=med.frequency,
                        duration_value=med.duration_value,
                        duration_unit=med.duration_unit,
                        special_instructions=med.special_instructions,
                        allow_refills=med.allow_refills,
                        refills_allowed=med.refills_allowed,
                        order=med.order,
                    )

            messages.success(request, f'Prescripcion {prescription.prescription_number} creada exitosamente.')
            # Redirect to the appropriate view based on prescription type
            from django.urls import reverse
            if hospitalized_patient:
                return redirect(reverse('doctor-prescriptions') + '?view=hospitalizados')
            return redirect('doctor-prescriptions')

        except Patient.DoesNotExist:
            messages.error(request, 'Paciente no encontrado.')
        except Exception as e:
            messages.error(request, f'Error al crear la prescripcion: {str(e)}')

    # Get the patient from the active consultation (priority) or hospitalized patient
    consultation_patient = None
    if hospitalized_patient:
        # For hospitalized patients, use the hospitalized patient
        consultation_patient = hospitalized_patient
    elif active_consultation and active_consultation.patient:
        consultation_patient = active_consultation.patient
    elif active_emergency and active_emergency.patient:
        consultation_patient = active_emergency.patient

    # Get patients with CONFIRMED appointments for today (patients "en curso") as fallback
    from appointments.models import Appointment, AppointmentStatus
    from datetime import datetime, date, time as dt_time

    today_start = datetime.combine(date.today(), dt_time.min)
    today_end = datetime.combine(date.today(), dt_time.max)

    # Get patients with confirmed appointments today with this doctor
    current_appointments = Appointment.objects.filter(
        doctor=doctor,
        status=AppointmentStatus.CONFIRMED,
        start_at__gte=today_start,
        start_at__lte=today_end
    ).select_related('patient')

    # Get unique patients from current appointments
    patient_ids = current_appointments.values_list('patient_id', flat=True).distinct()
    patients_from_appointments = Patient.objects.filter(id__in=patient_ids, is_active=True).order_by('first_name', 'last_name')

    # Combine: consultation patient first, then other patients
    if consultation_patient:
        # Ensure consultation patient is first and included
        other_patient_ids = [p.id for p in patients_from_appointments if p.id != consultation_patient.id]
        patients = [consultation_patient] + list(Patient.objects.filter(id__in=other_patient_ids, is_active=True).order_by('first_name', 'last_name'))
    else:
        patients = list(patients_from_appointments)

    templates = PrescriptionTemplate.objects.filter(doctor=doctor, is_active=True).prefetch_related('medications') if doctor else []

    context.update({
        'active_nav': 'prescriptions',
        'title': 'Crear Prescripcion',
        'patients': patients,
        'templates': templates,
        'today': date.today().strftime('%Y-%m-%d'),
        'has_current_patients': len(patients) > 0 or consultation_patient is not None,
        'consultation_patient': consultation_patient,
        'is_hospitalized': hospitalized_patient is not None,
        'hospitalized_allotment': hospitalized_allotment,
    })
    return render(request, "doctor/prescription_create.html", context)


def doctor_prescription_templates(request):
    """Doctor prescription templates (Medicine Templates) view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    from ui.models import PrescriptionTemplate

    doctor = context.get('doctor')
    templates = []
    if doctor:
        templates = PrescriptionTemplate.objects.filter(
            doctor=doctor,
            is_active=True
        ).prefetch_related('medications').order_by('-created_at')

    context['active_nav'] = 'prescriptions'
    context['title'] = 'Plantillas de Medicamentos'
    context['templates'] = templates
    context['templates_count'] = templates.count()

    return render(request, "doctor/templates.html", context)


@login_required(login_url="/")
def doctor_labs(request):
    """Doctor lab results view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'labs'
    context['title'] = 'Exámenes y Laboratorio'
    return render(request, "doctor/labs.html", context)


@login_required(login_url="/")
def doctor_records(request):
    """Doctor medical records view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'records'
    context['title'] = 'Historiales Médicos'
    return render(request, "doctor/records.html", context)


@login_required(login_url="/")
def doctor_messages(request):
    """Doctor messages/chat view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'messages'
    context['title'] = 'Mensajes'
    return render(request, "doctor/messages.html", context)


@login_required(login_url="/")
def doctor_profile(request):
    """Doctor profile view."""
    from django.db.models import Count, Avg
    from django.utils import timezone
    from datetime import timedelta
    from appointments.models import Appointment
    from ui.models import Notification

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')
    user = request.user

    # Calculate real stats
    stats = {}

    if doctor:
        # Total patients attended
        total_patients = Appointment.objects.filter(
            doctor=doctor,
            status='completed'
        ).values('patient').distinct().count()
        stats['total_patients'] = total_patients

        # Consultations this month
        first_day_of_month = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        consultations_this_month = Appointment.objects.filter(
            doctor=doctor,
            status='completed',
            start_at__gte=first_day_of_month
        ).count()
        stats['consultations_this_month'] = consultations_this_month

        # Average rating (if reviews exist)
        from ui.models import DoctorReview
        avg_rating = DoctorReview.objects.filter(
            doctor=doctor
        ).aggregate(avg=Avg('rating'))['avg']
        stats['rating'] = round(avg_rating, 1) if avg_rating else None

        # Member since
        stats['member_since'] = doctor.created_at if hasattr(doctor, 'created_at') else user.date_joined

        # Departments
        from departments.models import DepartmentStaffAssignment
        departments = DepartmentStaffAssignment.objects.filter(
            staff=doctor
        ).select_related('department')
        context['departments'] = [d.department for d in departments]
    else:
        stats['total_patients'] = 0
        stats['consultations_this_month'] = 0
        stats['rating'] = None
        stats['member_since'] = user.date_joined

    context['stats'] = stats

    # Get notifications
    notifications_qs = Notification.objects.filter(user=user).order_by('-created_at')
    context['notifications'] = notifications_qs[:10]
    context['unread_notifications_count'] = notifications_qs.filter(is_read=False).count()

    context['active_nav'] = 'profile'
    context['title'] = 'Mi Perfil'
    return render(request, "doctor/profile.html", context)


@login_required(login_url="/")
def doctor_reviews(request):
    """Doctor reviews view - shows reviews for doctor's department."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'reviews'
    context['title'] = 'Resenas'

    from ui.models import DoctorReview
    from django.db.models import Avg

    doctor = context.get('doctor')
    reviews = []
    avg_rating = 0
    stats = {'five_star_pct': 0, 'four_star_pct': 0, 'three_star_pct': 0, 'two_star_pct': 0, 'one_star_pct': 0}
    if doctor:
        reviews = list(
            DoctorReview.objects.filter(doctor=doctor)
            .select_related('patient')
            .order_by('-created_at')
        )
        total = len(reviews)
        if total:
            avg_rating = round(sum(r.rating for r in reviews) / total, 1)
            counts = {i: sum(1 for r in reviews if r.rating == i) for i in range(1, 6)}
            stats = {
                'five_star_pct': round(counts[5] * 100 / total),
                'four_star_pct': round(counts[4] * 100 / total),
                'three_star_pct': round(counts[3] * 100 / total),
                'two_star_pct': round(counts[2] * 100 / total),
                'one_star_pct': round(counts[1] * 100 / total),
            }
    context['reviews'] = reviews
    context['avg_rating'] = avg_rating
    context['stats'] = stats
    context['total_reviews'] = len(reviews)
    return render(request, "doctor/reviews.html", context)


@login_required(login_url="/")
def api_doctor_review_respond(request, review_id):
    """El doctor responde a una resena."""
    import json as _json
    from django.http import JsonResponse
    from django.utils import timezone as _tz
    from ui.models import DoctorReview
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)
    doctor = context.get('doctor')
    try:
        review = DoctorReview.objects.get(id=review_id, doctor=doctor)
    except DoctorReview.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Resena no encontrada'}, status=404)
    try:
        data = _json.loads(request.body or '{}')
    except Exception:
        data = {}
    text = (data.get('response') or '').strip()
    if not text:
        return JsonResponse({'success': False, 'error': 'Escribe una respuesta'}, status=400)
    review.response = text
    review.response_date = _tz.now()
    review.responded_by = request.user
    review.save(update_fields=['response', 'response_date', 'responded_by'])
    return JsonResponse({'success': True, 'response': text})


@login_required(login_url="/")
def api_doctor_review_helpful(request, review_id):
    """Marca una resena como util (+1)."""
    from django.http import JsonResponse
    from ui.models import DoctorReview
    try:
        review = DoctorReview.objects.get(id=review_id)
    except DoctorReview.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Resena no encontrada'}, status=404)
    review.helpful_count = (review.helpful_count or 0) + 1
    review.save(update_fields=['helpful_count'])
    return JsonResponse({'success': True, 'helpful_count': review.helpful_count})


@login_required(login_url="/")
def doctor_settings(request):
    """Doctor settings view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'settings'
    context['title'] = 'Ajustes'

    from ui.models import GeneralSettings
    hospital_settings = GeneralSettings.load()
    context['hospital_settings'] = hospital_settings

    return render(request, "doctor/settings.html", context)


@login_required(login_url="/")
def doctor_chat(request):
    """Doctor chat view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'chat'
    context['title'] = 'Chat'
    return render(request, "doctor/chat.html", context)


@login_required(login_url="/")
def doctor_support(request):
    """Doctor support center view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    from ui.models import SupportTicket, SupportFAQ

    tickets = SupportTicket.objects.filter(created_by=request.user).order_by('-created_at')
    faqs = SupportFAQ.objects.filter(is_active=True).filter(
        Q(target_role='') | Q(target_role='DOCTOR')
    )

    context['active_nav'] = 'support'
    context['title'] = 'Centro de Soporte'
    context['tickets'] = tickets
    context['faqs'] = faqs
    return render(request, "doctor/support.html", context)


@login_required(login_url="/")
def doctor_email(request):
    """Doctor email view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'email'
    context['title'] = 'Correo'
    return render(request, "doctor/email.html", context)


@login_required(login_url="/")
def doctor_surveys(request):
    """Doctor surveys view - shows surveys for doctor's department."""
    from django.db.models import Avg, Count, Q, Exists, OuterRef
    from datetime import date
    from ui.models import Survey, SurveyResponse, SurveyStatus, SurveyTargetAudience
    from departments.models import DepartmentStaffAssignment

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')
    department = None
    departments = []

    # Get doctor's departments
    if doctor:
        # Get from active assignments
        assignments = DepartmentStaffAssignment.objects.filter(
            staff=doctor, is_active=True
        ).select_related('department')
        departments = [a.department for a in assignments if a.department]

        # Also check job_position department
        if doctor.job_position and doctor.job_position.department:
            if doctor.job_position.department not in departments:
                departments.append(doctor.job_position.department)

        # Use first department as primary
        if departments:
            department = departments[0]

    # Get department filter from request
    selected_dept_id = request.GET.get('department')
    if selected_dept_id and selected_dept_id != 'all':
        try:
            selected_dept = next((d for d in departments if str(d.id) == selected_dept_id), None)
            if selected_dept:
                department = selected_dept
        except (ValueError, StopIteration):
            pass

    # Status filter
    status_filter = request.GET.get('status', 'all')

    # Build survey query - filter by department(s) and target_audience for staff
    # Only show surveys targeted at STAFF or ALL (not PATIENTS only)
    staff_audience_filter = Q(target_audience__in=[SurveyTargetAudience.STAFF, SurveyTargetAudience.ALL])

    if departments and doctor:
        dept_ids = [d.id for d in departments]
        # Show surveys that are:
        # 1. For doctor's departments OR global (no department)
        # 2. Targeted at STAFF or ALL
        # 3. Either no target_employees OR doctor is in target_employees
        surveys_qs = Survey.objects.filter(
            Q(department__id__in=dept_ids) | Q(department__isnull=True),
            staff_audience_filter,
            is_active=True
        ).filter(
            Q(target_employees__isnull=True) | Q(target_employees=doctor)
        ).distinct()
    elif doctor:
        # No department assigned, only show global surveys targeted at this employee
        surveys_qs = Survey.objects.filter(
            department__isnull=True,
            is_active=True
        ).filter(
            staff_audience_filter
        ).filter(
            Q(target_employees__isnull=True) | Q(target_employees=doctor)
        ).distinct()
    else:
        # No doctor context, show nothing
        surveys_qs = Survey.objects.none()

    # Apply status filter
    if status_filter == 'active':
        surveys_qs = surveys_qs.filter(status=SurveyStatus.ACTIVE)
    elif status_filter == 'closed':
        surveys_qs = surveys_qs.filter(status=SurveyStatus.CLOSED)
    elif status_filter == 'draft':
        surveys_qs = surveys_qs.filter(status=SurveyStatus.DRAFT)

    # Annotate with response stats
    surveys = surveys_qs.annotate(
        response_count_db=Count('responses'),
        avg_rating_db=Avg('responses__rating')
    ).select_related('department').order_by('-created_at')

    # Calculate stats for selected department(s)
    today = date.today()
    active_surveys_count = surveys_qs.filter(status=SurveyStatus.ACTIVE).count()

    # Get responses for this month - filter by same criteria as surveys
    first_day_of_month = today.replace(day=1)
    if departments and doctor:
        dept_ids = [d.id for d in departments]
        monthly_responses = SurveyResponse.objects.filter(
            Q(survey__department__id__in=dept_ids) | Q(survey__department__isnull=True),
            Q(survey__target_audience__in=[SurveyTargetAudience.STAFF, SurveyTargetAudience.ALL]),
            Q(survey__target_employees__isnull=True) | Q(survey__target_employees=doctor),
            created_at__gte=first_day_of_month
        ).distinct().count()
        all_responses = SurveyResponse.objects.filter(
            Q(survey__department__id__in=dept_ids) | Q(survey__department__isnull=True),
            Q(survey__target_audience__in=[SurveyTargetAudience.STAFF, SurveyTargetAudience.ALL]),
            Q(survey__target_employees__isnull=True) | Q(survey__target_employees=doctor)
        ).distinct()
    elif doctor:
        monthly_responses = SurveyResponse.objects.filter(
            Q(survey__department__isnull=True),
            Q(survey__target_audience__in=[SurveyTargetAudience.STAFF, SurveyTargetAudience.ALL]),
            Q(survey__target_employees__isnull=True) | Q(survey__target_employees=doctor),
            Q(created_at__gte=first_day_of_month)
        ).distinct().count()
        all_responses = SurveyResponse.objects.filter(
            Q(survey__department__isnull=True),
            Q(survey__target_audience__in=[SurveyTargetAudience.STAFF, SurveyTargetAudience.ALL]),
            Q(survey__target_employees__isnull=True) | Q(survey__target_employees=doctor)
        ).distinct()
    else:
        monthly_responses = 0
        all_responses = SurveyResponse.objects.none()

    avg_rating = all_responses.aggregate(avg=Avg('rating'))['avg']
    avg_rating = round(avg_rating, 1) if avg_rating else 0

    # Calculate average completion rate
    total_completion = 0
    survey_count = surveys.count()
    for s in surveys:
        total_completion += s.completion_rate
    avg_completion = round(total_completion / survey_count) if survey_count > 0 else 0

    # Get recent responses - filter by same criteria as surveys
    if departments and doctor:
        dept_ids = [d.id for d in departments]
        recent_responses = SurveyResponse.objects.filter(
            Q(survey__department__id__in=dept_ids) | Q(survey__department__isnull=True),
            Q(survey__target_audience__in=[SurveyTargetAudience.STAFF, SurveyTargetAudience.ALL]),
            Q(survey__target_employees__isnull=True) | Q(survey__target_employees=doctor)
        ).select_related('survey', 'survey__department', 'patient').distinct().order_by('-created_at')[:10]
    elif doctor:
        recent_responses = SurveyResponse.objects.filter(
            Q(survey__department__isnull=True),
            Q(survey__target_audience__in=[SurveyTargetAudience.STAFF, SurveyTargetAudience.ALL]),
            Q(survey__target_employees__isnull=True) | Q(survey__target_employees=doctor)
        ).select_related('survey', 'survey__department', 'patient').distinct().order_by('-created_at')[:10]
    else:
        recent_responses = []

    context.update({
        'active_nav': 'surveys',
        'title': 'Encuestas',
        'surveys': surveys,
        'departments': departments,
        'current_department': department,
        'selected_dept_id': selected_dept_id,
        'status_filter': status_filter,
        'active_surveys_count': active_surveys_count,
        'monthly_responses': monthly_responses,
        'avg_rating': avg_rating,
        'avg_completion': avg_completion,
        'recent_responses': recent_responses,
        'today': today,
    })
    return render(request, "doctor/surveys.html", context)


@login_required(login_url="/")
def doctor_calendar(request):
    """Doctor personal calendar view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'calendar'
    context['title'] = 'Calendario'
    return render(request, "doctor/calendar.html", context)


@login_required(login_url="/")
def doctor_lab_reports(request):
    """Doctor lab reports view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'lab_reports'
    context['title'] = 'Reportes de Laboratorio'
    return render(request, "doctor/lab_reports.html", context)


@login_required(login_url="/")
def doctor_notes(request):
    """Doctor clinical notes view."""
    context, response = require_doctor_access(request)
    if response:
        return response

    context['active_nav'] = 'notes'
    context['title'] = 'Notas Clínicas'

    doctor = context.get('doctor')
    if doctor:
        from ui.models import DoctorNote
        from patients.models import Patient
        from records.models import MedicalRecord

        # Get all notes for this doctor
        notes = DoctorNote.objects.filter(doctor=doctor).select_related('patient').order_by('-created_at')
        context['notes'] = notes

        # Get clinical notes from medical records (notes written during consultations)
        medical_records_with_notes = MedicalRecord.objects.filter(
            doctor=doctor,
            clinical_notes__isnull=False
        ).exclude(
            clinical_notes=''
        ).select_related('patient').order_by('-created_at')[:50]
        context['medical_records_notes'] = medical_records_with_notes

        # Get patients for dropdown
        my_patients = Patient.objects.filter(primary_doctor=doctor).order_by('last_name', 'first_name')
        context['my_patients'] = my_patients

    return render(request, "doctor/notes.html", context)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_note_create(request):
    """API endpoint to create a doctor note."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        import json
        data = json.loads(request.body)
        patient_id = data.get('patient_id')
        content = data.get('content', '').strip()
        note_type = data.get('note_type', 'consulta')

        if not patient_id:
            return JsonResponse({'success': False, 'error': 'Paciente requerido'}, status=400)
        if not content:
            return JsonResponse({'success': False, 'error': 'Contenido requerido'}, status=400)

        from patients.models import Patient
        from ui.models import DoctorNote

        patient = Patient.objects.get(id=patient_id)

        note = DoctorNote.objects.create(
            patient=patient,
            doctor=doctor,
            note_type=note_type,
            content=content
        )

        return JsonResponse({
            'success': True,
            'note_id': note.id,
            'message': 'Nota creada exitosamente'
        })

    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_template_create(request):
    """API endpoint to create a prescription template."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        import json
        data = json.loads(request.body)
        name = data.get('name', '').strip()
        diagnosis = data.get('diagnosis', '').strip()
        medications = data.get('medications', [])

        if not name:
            return JsonResponse({'success': False, 'error': 'Nombre requerido'}, status=400)
        if not medications or len(medications) == 0:
            return JsonResponse({'success': False, 'error': 'Al menos un medicamento requerido'}, status=400)

        from ui.models import PrescriptionTemplate, PrescriptionTemplateMedication

        template = PrescriptionTemplate.objects.create(
            name=name,
            doctor=doctor,
            diagnosis=diagnosis,
            is_active=True
        )

        for med in medications:
            PrescriptionTemplateMedication.objects.create(
                template=template,
                name=med.get('name', ''),
                dosage=med.get('dosage', ''),
                route=med.get('route', 'ORAL'),
                frequency=med.get('frequency', 'ONCE_DAILY'),
                duration_value=med.get('duration_value', 30),
                duration_unit=med.get('duration_unit', 'DAYS')
            )

        return JsonResponse({
            'success': True,
            'template_id': template.id,
            'message': 'Plantilla creada exitosamente'
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_template_delete(request, template_id):
    """API endpoint to delete a prescription template."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        from ui.models import PrescriptionTemplate

        template = PrescriptionTemplate.objects.get(id=template_id, doctor=doctor)
        template.delete()

        return JsonResponse({
            'success': True,
            'message': 'Plantilla eliminada exitosamente'
        })

    except PrescriptionTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Plantilla no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_template_detail(request, template_id):
    """API endpoint to get template details including medications."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        from ui.models import PrescriptionTemplate

        template = PrescriptionTemplate.objects.get(id=template_id, doctor=doctor)
        medications = []

        for med in template.medications.all():
            medications.append({
                'name': med.name,
                'dosage': med.dosage,
                'route': med.route,
                'frequency': med.frequency,
                'duration_value': med.duration_value,
                'duration_unit': med.duration_unit,
                'special_instructions': getattr(med, 'special_instructions', '') or '',
                'refills': getattr(med, 'refills', 0) or 0
            })

        return JsonResponse({
            'success': True,
            'id': template.id,
            'name': template.name,
            'diagnosis': template.diagnosis or '',
            'medications': medications,
            'usage_count': getattr(template, 'usage_count', 0) or 0,
            'usage_this_month': 0
        })

    except PrescriptionTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Plantilla no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_template_update(request, template_id):
    """API endpoint to update a prescription template."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        import json
        from ui.models import PrescriptionTemplate, PrescriptionTemplateMedication

        data = json.loads(request.body)
        name = data.get('name', '').strip()
        diagnosis = data.get('diagnosis', '').strip()
        medications = data.get('medications', [])

        if not name:
            return JsonResponse({'success': False, 'error': 'Nombre requerido'}, status=400)
        if not medications or len(medications) == 0:
            return JsonResponse({'success': False, 'error': 'Al menos un medicamento requerido'}, status=400)

        template = PrescriptionTemplate.objects.get(id=template_id, doctor=doctor)
        template.name = name
        template.diagnosis = diagnosis
        template.save()

        # Delete existing medications and add new ones
        template.medications.all().delete()

        for med_data in medications:
            PrescriptionTemplateMedication.objects.create(
                template=template,
                name=med_data.get('name', ''),
                dosage=med_data.get('dosage', ''),
                route=med_data.get('route', 'ORAL'),
                frequency=med_data.get('frequency', 'ONCE_DAILY'),
                duration_value=med_data.get('duration_value', 30),
                duration_unit=med_data.get('duration_unit', 'DAYS')
            )

        return JsonResponse({
            'success': True,
            'message': 'Plantilla actualizada exitosamente',
            'template_id': template.id
        })

    except PrescriptionTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Plantilla no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ============ HOSPITAL MEDICATION TEMPLATE APIs ============

@login_required(login_url="/")
def api_hospital_medication_templates_list(request):
    """API endpoint to list hospital medication templates for a doctor."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        from ui.models import HospitalMedicationTemplate

        templates = HospitalMedicationTemplate.objects.filter(
            doctor=doctor,
            is_active=True
        ).prefetch_related('medications').order_by('name')

        templates_data = []
        for template in templates:
            medications = []
            for med in template.medications.all():
                medications.append({
                    'name': med.name,
                    'dosage': med.dosage,
                    'route': med.route,
                    'frequency': med.frequency,
                    'duration_value': med.duration_value,
                    'duration_unit': med.duration_unit,
                    'instructions': med.special_instructions
                })
            templates_data.append({
                'id': template.id,
                'name': template.name,
                'diagnosis': template.diagnosis,
                'medications': medications,
                'medications_count': len(medications)
            })

        return JsonResponse({
            'success': True,
            'templates': templates_data
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_hospital_medication_template_create(request):
    """API endpoint to create a hospital medication template."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        import json
        data = json.loads(request.body)
        name = data.get('name', '').strip()
        diagnosis = data.get('diagnosis', '').strip()
        notes = data.get('notes', '').strip()
        medications = data.get('medications', [])

        if not name:
            return JsonResponse({'success': False, 'error': 'Nombre requerido'}, status=400)
        if not medications or len(medications) == 0:
            return JsonResponse({'success': False, 'error': 'Al menos un medicamento requerido'}, status=400)

        from ui.models import HospitalMedicationTemplate, HospitalMedicationTemplateMedication

        template = HospitalMedicationTemplate.objects.create(
            name=name,
            doctor=doctor,
            diagnosis=diagnosis,
            notes=notes,
            is_active=True
        )

        for idx, med in enumerate(medications):
            HospitalMedicationTemplateMedication.objects.create(
                template=template,
                name=med.get('name', ''),
                dosage=med.get('dosage', ''),
                route=med.get('route', 'ORAL'),
                frequency=med.get('frequency', 'ONCE_DAILY'),
                duration_value=med.get('duration_value', 3),
                duration_unit=med.get('duration_unit', 'DAYS'),
                special_instructions=med.get('instructions', ''),
                order=idx
            )

        return JsonResponse({
            'success': True,
            'template_id': template.id,
            'message': 'Plantilla creada exitosamente'
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_hospital_medication_template_detail(request, template_id):
    """API endpoint to get hospital medication template details."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        from ui.models import HospitalMedicationTemplate

        template = HospitalMedicationTemplate.objects.get(id=template_id, doctor=doctor)
        medications = []

        for med in template.medications.all():
            medications.append({
                'name': med.name,
                'dosage': med.dosage,
                'route': med.route,
                'frequency': med.frequency,
                'duration_value': med.duration_value,
                'duration_unit': med.duration_unit,
                'instructions': med.special_instructions
            })

        return JsonResponse({
            'success': True,
            'template': {
                'id': template.id,
                'name': template.name,
                'diagnosis': template.diagnosis,
                'notes': template.notes
            },
            'medications': medications
        })

    except HospitalMedicationTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Plantilla no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_hospital_medication_template_delete(request, template_id):
    """API endpoint to delete a hospital medication template."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        from ui.models import HospitalMedicationTemplate

        template = HospitalMedicationTemplate.objects.get(id=template_id, doctor=doctor)
        template.delete()

        return JsonResponse({
            'success': True,
            'message': 'Plantilla eliminada exitosamente'
        })

    except HospitalMedicationTemplate.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Plantilla no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_profile_photo(request):
    """API endpoint to upload doctor profile photo."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        photo = request.FILES.get('photo')
        if not photo:
            return JsonResponse({'success': False, 'error': 'No se seleccionó ninguna imagen'}, status=400)

        # Validate file type
        allowed_types = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
        if photo.content_type not in allowed_types:
            return JsonResponse({'success': False, 'error': 'Tipo de archivo no permitido. Use JPG, PNG, GIF o WEBP.'}, status=400)

        # Validate file size (max 5MB)
        max_size = 5 * 1024 * 1024
        if photo.size > max_size:
            return JsonResponse({'success': False, 'error': 'El archivo es demasiado grande. Máximo 5MB.'}, status=400)

        # Delete old photo if exists
        old_photo = doctor.photo
        if old_photo:
            old_photo.delete(save=False)

        # Save file manually and update database directly to bypass full_clean()
        from django.core.files.storage import default_storage
        from staff.models import MedicalStaff
        import os

        # Generate unique filename
        ext = os.path.splitext(photo.name)[1]
        filename = f"staff_photos/doctor_{doctor.pk}{ext}"

        # Save file to storage
        saved_name = default_storage.save(filename, photo)

        # Update database directly (bypasses model's save() which calls full_clean())
        MedicalStaff.objects.filter(pk=doctor.pk).update(photo=saved_name)

        # Refresh doctor to get the new photo URL
        doctor.refresh_from_db()

        return JsonResponse({
            'success': True,
            'message': 'Foto actualizada exitosamente',
            'photo_url': doctor.photo.url if doctor.photo else None
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_support_ticket_create(request):
    """API endpoint to create a support ticket."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        import json
        from ui.models import SupportTicket, SupportTicketPriority, SupportTicketCategory

        data = json.loads(request.body)
        subject = data.get('subject', '').strip()
        category = data.get('category', 'other').strip()
        priority = data.get('priority', 'medium').strip().upper()
        description = data.get('description', '').strip()

        if not subject:
            return JsonResponse({'success': False, 'error': 'Asunto requerido'}, status=400)
        if not description:
            return JsonResponse({'success': False, 'error': 'Descripción requerida'}, status=400)

        # Validate priority
        if priority not in [p.value for p in SupportTicketPriority]:
            priority = SupportTicketPriority.MEDIUM

        # Validate category
        if category not in [c.value for c in SupportTicketCategory]:
            category = SupportTicketCategory.OTHER

        ticket = SupportTicket.objects.create(
            created_by=request.user,
            subject=subject,
            category=category,
            priority=priority,
            description=description
        )

        return JsonResponse({
            'success': True,
            'message': 'Ticket creado exitosamente',
            'ticket_id': ticket.id
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_call_patient(request):
    """API endpoint para llamar a un paciente desde la sala de espera del doctor."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        from ui.models import WaitingQueueTicket
        import json

        data = json.loads(request.body)
        ticket_id = data.get('ticket_id')

        if not ticket_id:
            return JsonResponse({'success': False, 'error': 'ticket_id requerido'}, status=400)

        ticket = WaitingQueueTicket.objects.get(id=ticket_id)

        # Aquí se podría enviar una señal a la pantalla de TV o sistema de audio
        # Por ahora solo registramos que fue llamado

        return JsonResponse({
            'success': True,
            'message': f'Paciente {ticket.patient_name or "sin nombre"} llamado',
            'ticket_number': ticket.doctor_ticket_number or ticket.ticket_number
        })

    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_doctor_start_consultation(request):
    """API endpoint para iniciar consulta - marca el ticket como atendido."""
    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        from ui.models import WaitingQueueTicket
        from django.utils import timezone
        import json

        TicketStatus = WaitingQueueTicket.TicketStatus

        data = json.loads(request.body)
        ticket_id = data.get('ticket_id')

        if not ticket_id:
            return JsonResponse({'success': False, 'error': 'ticket_id requerido'}, status=400)

        ticket = WaitingQueueTicket.objects.get(id=ticket_id)

        # Marcar como atendido por el doctor (usamos CANCELLED para sacarlo de la cola)
        ticket.status = TicketStatus.CANCELLED
        ticket.save()

        return JsonResponse({
            'success': True,
            'message': 'Consulta iniciada',
            'patient_id': ticket.patient.id if ticket.patient else None
        })

    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def doctor_notifications(request):
    """Doctor notifications page."""
    from ui.models import Notification

    context, response = require_doctor_access(request)
    if response:
        return response

    notifications = Notification.objects.filter(
        user=request.user
    ).order_by('-created_at')[:50]

    context.update({
        'active_nav': 'notifications',
        'page_title': 'Notificaciones',
        'notifications': notifications,
    })

    return render(request, "doctor/notifications.html", context)


@login_required(login_url="/")
def doctor_emergencias(request):
    """Doctor view for emergencies - filtered by doctor's department."""
    context, response = require_doctor_access(request)
    if response:
        return response

    from emergencies.models import EmergencyVisit, EmergencyVisitStatus
    from django.db.models import Q

    doctor = context.get('doctor')
    department = None
    if doctor and doctor.job_position:
        department = doctor.job_position.department

    # Filter visits by doctor's department OR where doctor is attending
    if department:
        visits = EmergencyVisit.objects.filter(
            Q(department=department) | Q(attending_doctor=doctor)
        ).exclude(
            status__in=[EmergencyVisitStatus.DISCHARGED, EmergencyVisitStatus.REFERRED]
        ).select_related(
            'patient', 'department', 'unit', 'attending_doctor', 'attending_doctor__user'
        ).order_by('-arrival_at')
    else:
        # If no department, show only visits where doctor is attending
        visits = EmergencyVisit.objects.filter(
            attending_doctor=doctor
        ).exclude(
            status__in=[EmergencyVisitStatus.DISCHARGED, EmergencyVisitStatus.REFERRED]
        ).select_related(
            'patient', 'department', 'unit', 'attending_doctor', 'attending_doctor__user'
        ).order_by('-arrival_at') if doctor else EmergencyVisit.objects.none()

    # Stats by status
    stats = {
        'registered': visits.filter(status=EmergencyVisitStatus.REGISTERED).count(),
        'waiting': visits.filter(status=EmergencyVisitStatus.WAITING).count(),
        'called': visits.filter(status=EmergencyVisitStatus.CALLED).count(),
        'in_consultation': visits.filter(status=EmergencyVisitStatus.IN_CONSULTATION).count(),
        'pending_pharmacy': visits.filter(status=EmergencyVisitStatus.PENDING_PHARMACY).count(),
        'total': visits.count(),
    }

    # Get departments for hospitalization (those with rooms for patient stays)
    from departments.models import Department, DepartmentStayModel
    hospitalization_departments = Department.objects.filter(
        is_active=True,
        stay_model__in=[DepartmentStayModel.SHORT_STAY, DepartmentStayModel.LONG_STAY]
    ).exclude(code='emergencias').order_by('name')

    context.update({
        'active_nav': 'emergencias',
        'title': 'Emergencias',
        'visits': visits,
        'stats': stats,
        'department': department,
        'statuses': EmergencyVisitStatus.choices,
        'hospitalization_departments': hospitalization_departments,
    })
    return render(request, "doctor/emergencias.html", context)


@login_required(login_url="/")
def api_notification_mark_read(request, notification_id):
    """API to mark a single notification as read."""
    from ui.models import Notification

    try:
        notification = Notification.objects.get(id=notification_id, user=request.user)
        notification.is_read = True
        notification.save()
        return JsonResponse({'success': True})
    except Notification.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'No encontrada'}, status=404)


@login_required(login_url="/")
def api_notification_delete(request, notification_id):
    """API to delete a notification."""
    from ui.models import Notification

    try:
        notification = Notification.objects.get(id=notification_id, user=request.user)
        notification.delete()
        return JsonResponse({'success': True})
    except Notification.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'No encontrada'}, status=404)


@login_required(login_url="/")
def api_notifications_mark_all_read(request):
    """API to mark all notifications as read."""
    from ui.models import Notification

    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return JsonResponse({'success': True})


@login_required(login_url="/")
def api_notifications_clear_all(request):
    """API to delete all notifications for the current user."""
    from ui.models import Notification

    Notification.objects.filter(user=request.user).delete()
    return JsonResponse({'success': True})


@login_required(login_url="/")
def doctor_orders(request):
    """Doctor orders view - list and create medical orders."""
    from appointments.models import ConsultationOrder, ConsultationOrderType, ConsultationOrderStatus
    from patients.models import Patient, HospitalOrder, HospitalOrderType, HospitalOrderStatus, HospitalOrderPriority
    from rooms.models import RoomAllotment, AllotmentStatus
    from ui.models import MedicalExam, LabOrder, WaitingQueueTicket, GeneralSettings

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')
    status_filter = request.GET.get('status', 'all')
    view_mode = request.GET.get('view', 'consultas')  # 'consultas' or 'hospitalizados'

    # Load clinic settings
    clinic_settings = GeneralSettings.load()

    # Check if doctor has hospitalized patients (as attending or floor doctor)
    from django.db.models import Q
    hospitalized_patients = []
    hospital_orders = []
    if doctor:
        hospitalized_allotments = RoomAllotment.objects.filter(
            status=AllotmentStatus.ACTIVE
        ).filter(
            Q(attending_doctor=doctor) | Q(floor_doctor=doctor)
        ).select_related('patient', 'room', 'department').order_by('patient__last_name')

        hospitalized_patients = list(hospitalized_allotments)

        # Get hospital orders for these patients if viewing hospitalizados
        if hospitalized_patients:
            patient_ids = [a.patient_id for a in hospitalized_patients]
            hospital_orders = HospitalOrder.objects.filter(
                patient_id__in=patient_ids
            ).select_related('patient', 'doctor', 'doctor__user').order_by('-created_at')[:50]

    # Verificar si tiene consulta activa (regular o emergencia)
    today = timezone.now().date()
    active_consultation = None
    active_emergency = None
    if doctor:
        active_consultation = WaitingQueueTicket.objects.filter(
            assigned_doctor=doctor,
            date=today,
            status=WaitingQueueTicket.TicketStatus.IN_CONSULTATION
        ).select_related('patient').first()

        if not active_consultation:
            # Check for active emergency consultation
            from emergencies.models import EmergencyVisit, EmergencyVisitStatus
            active_emergency = EmergencyVisit.objects.filter(
                attending_doctor=doctor,
                status=EmergencyVisitStatus.IN_CONSULTATION
            ).select_related('patient').first()

    if doctor:
        # Excluir LAB e IMAGING porque ya se muestran a través de lab_orders
        orders = ConsultationOrder.objects.filter(doctor=doctor).exclude(
            order_type__in=['LAB', 'IMAGING']
        ).select_related(
            'patient', 'appointment'
        ).order_by('-created_at')

        # Apply status filter
        if status_filter == 'PENDING':
            orders = orders.filter(status=ConsultationOrderStatus.PENDING)
        elif status_filter == 'IN_PROGRESS':
            orders = orders.filter(status=ConsultationOrderStatus.IN_PROGRESS)
        elif status_filter == 'COMPLETED':
            orders = orders.filter(status=ConsultationOrderStatus.COMPLETED)

        # Get patients for dropdown - only show patient in active consultation or all attended patients
        if active_consultation:
            my_patients = Patient.objects.filter(id=active_consultation.patient_id)
        elif active_emergency:
            my_patients = Patient.objects.filter(id=active_emergency.patient_id)
        else:
            my_patients = Patient.objects.filter(
                appointments__doctor=doctor,
                appointments__status='ATTENDED'
            ).distinct().order_by('last_name', 'first_name')

        # Get lab orders for display (exclude cancelled)
        from ui.models import LabOrderStatus
        lab_orders = LabOrder.objects.filter(
            created_by=request.user
        ).exclude(
            status=LabOrderStatus.CANCELLED
        ).select_related('patient').prefetch_related('items__exam').order_by('-ordered_at')[:20]
    else:
        orders = ConsultationOrder.objects.none()
        my_patients = Patient.objects.none()
        lab_orders = LabOrder.objects.none()

    # Obtener catálogo de exámenes separados por categoría
    from ui.models import ExamCategory
    lab_exams = MedicalExam.objects.filter(is_active=True, category=ExamCategory.LABORATORIO).order_by('name')
    imaging_exams = MedicalExam.objects.filter(is_active=True, category=ExamCategory.IMAGENES).order_by('name')

    # Build active consultation info for template
    active_consultation_info = None
    if active_consultation:
        active_consultation_info = {
            'ticket_id': active_consultation.id,
            'ticket_number': active_consultation.doctor_ticket_number or active_consultation.ticket_number,
            'patient_name': active_consultation.patient.full_name if active_consultation.patient else active_consultation.patient_name,
            'patient_id': active_consultation.patient.id if active_consultation.patient else None,
            'is_emergency': False,
        }
    elif active_emergency:
        active_consultation_info = {
            'ticket_id': active_emergency.id,
            'ticket_number': f'EMG-{active_emergency.id}',
            'patient_name': active_emergency.patient.full_name,
            'patient_id': active_emergency.patient.id,
            'is_emergency': True,
        }

    # Get hospital medication templates for this doctor
    from ui.models import HospitalMedicationTemplate
    hospital_med_templates = []
    if doctor and hospitalized_patients:
        hospital_med_templates = HospitalMedicationTemplate.objects.filter(
            doctor=doctor,
            is_active=True
        ).prefetch_related('medications').order_by('name')

    context.update({
        'active_nav': 'orders',
        'title': 'Órdenes Médicas',
        'orders': orders,
        'my_patients': my_patients,
        'order_types': ConsultationOrderType.choices,
        'order_statuses': ConsultationOrderStatus.choices,
        'lab_exams': lab_exams,
        'imaging_exams': imaging_exams,
        'lab_orders': lab_orders,
        'active_consultation': active_consultation_info,
        'has_active_consultation': active_consultation is not None or active_emergency is not None,
        'clinic_settings': clinic_settings,
        'today_iso': today.strftime('%Y-%m-%d'),
        # Hospitalized patients data
        'view_mode': view_mode,
        'hospitalized_patients': hospitalized_patients,
        'hospital_orders': hospital_orders,
        'has_hospitalized_patients': len(hospitalized_patients) > 0,
        'hospital_order_types': HospitalOrderType.choices if hospitalized_patients else [],
        'hospital_order_priorities': HospitalOrderPriority.choices if hospitalized_patients else [],
        'hospital_med_templates': hospital_med_templates,
    })
    return render(request, "doctor/orders.html", context)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_order_create(request):
    """API endpoint to create a medical order."""
    from appointments.models import ConsultationOrder, ConsultationOrderType
    from patients.models import Patient, PatientNotification
    from ui.models import WaitingQueueTicket, MedicalExam, LabOrder, LabOrderItem, ExamCategory
    import uuid

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        import json
        data = json.loads(request.body)
        patient_id = data.get('patient_id')
        order_type = data.get('order_type', ConsultationOrderType.OTHER)
        title = data.get('title', '').strip()
        diagnosis = data.get('diagnosis', '').strip()
        description = data.get('description', '').strip()
        notes = data.get('notes', '').strip()
        referral_specialty = data.get('referral_specialty', '').strip()
        referral_reason = data.get('referral_reason', '').strip()
        referral_urgency = data.get('referral_urgency', 'NORMAL')
        valid_until = data.get('valid_until')
        # Therapy fields
        therapy_type = data.get('therapy_type', '').strip()
        therapy_sessions = data.get('therapy_sessions')
        therapy_frequency = data.get('therapy_frequency', '').strip()
        therapy_duration = data.get('therapy_duration')
        therapy_objectives = data.get('therapy_objectives', '').strip()
        therapy_precautions = data.get('therapy_precautions', '').strip()
        # Exam IDs
        lab_exam_ids = data.get('lab_exam_ids', [])
        imaging_exam_ids = data.get('imaging_exam_ids', [])

        if not patient_id:
            return JsonResponse({'success': False, 'error': 'Paciente requerido'}, status=400)

        patient = Patient.objects.get(id=patient_id)

        # Validar que el paciente está en consulta activa con este doctor
        from django.utils import timezone
        today = timezone.now().date()
        active_consultation = WaitingQueueTicket.objects.filter(
            patient=patient,
            assigned_doctor=doctor,
            date=today,
            status=WaitingQueueTicket.TicketStatus.IN_CONSULTATION
        ).exists()

        # Also check for emergency consultations
        if not active_consultation:
            from emergencies.models import EmergencyVisit, EmergencyVisitStatus
            active_consultation = EmergencyVisit.objects.filter(
                patient=patient,
                attending_doctor=doctor,
                status=EmergencyVisitStatus.IN_CONSULTATION
            ).exists()

        if not active_consultation:
            return JsonResponse({
                'success': False,
                'error': 'El paciente no está en consulta activa. Debe iniciar la consulta primero.'
            }, status=400)

        valid_until_date = None
        if valid_until:
            from datetime import datetime
            valid_until_date = datetime.strptime(valid_until, '%Y-%m-%d').date()

        # Handle LAB and/or IMAGING orders - create separate orders for each type
        created_orders = []
        doctor_name = f"{doctor.user.first_name} {doctor.user.last_name}" if doctor.user else "Tu medico"

        # Create LAB order if lab exams selected
        if lab_exam_ids:
            exams = MedicalExam.objects.filter(id__in=lab_exam_ids, is_active=True)
            if exams.exists():
                # Generate title from exam names
                exam_names = list(exams.values_list('name', flat=True))
                lab_title = ', '.join(exam_names[:3])
                if len(exam_names) > 3:
                    lab_title = f"{exam_names[0]}, {exam_names[1]} y {len(exam_names) - 2} mas"

                # Create LabOrder
                order_number = f"LAB-{timezone.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
                lab_order = LabOrder.objects.create(
                    order_number=order_number,
                    patient=patient,
                    category=ExamCategory.LABORATORIO,
                    created_by=request.user,
                    diagnosis=diagnosis,
                    notes=notes or description,
                )
                # Add items
                for exam in exams:
                    LabOrderItem.objects.create(order=lab_order, exam=exam)

                # Also create ConsultationOrder for tracking
                order = ConsultationOrder.objects.create(
                    patient=patient,
                    doctor=doctor,
                    order_type='LAB',
                    title=title or lab_title,
                    description=f"Orden de Laboratorio #{order_number}. Examenes: {lab_title}",
                    notes=notes,
                    valid_until=valid_until_date,
                )

                PatientNotification.objects.create(
                    patient=patient,
                    title="Nueva Orden de Laboratorio",
                    message=f"Dr. {doctor_name} te ha ordenado examenes: {lab_title}",
                    notification_type="ORDER",
                )

                created_orders.append({'type': 'LAB', 'order_id': order.id, 'lab_order_id': lab_order.id})

        # Create IMAGING order if imaging exams selected
        if imaging_exam_ids:
            exams = MedicalExam.objects.filter(id__in=imaging_exam_ids, is_active=True)
            if exams.exists():
                # Generate title from exam names
                exam_names = list(exams.values_list('name', flat=True))
                img_title = ', '.join(exam_names[:3])
                if len(exam_names) > 3:
                    img_title = f"{exam_names[0]}, {exam_names[1]} y {len(exam_names) - 2} mas"

                # Create LabOrder for imaging
                order_number = f"IMG-{timezone.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
                img_order = LabOrder.objects.create(
                    order_number=order_number,
                    patient=patient,
                    category=ExamCategory.IMAGENES,
                    created_by=request.user,
                    diagnosis=diagnosis,
                    notes=notes or description,
                )
                # Add items
                for exam in exams:
                    LabOrderItem.objects.create(order=img_order, exam=exam)

                # Also create ConsultationOrder for tracking
                order = ConsultationOrder.objects.create(
                    patient=patient,
                    doctor=doctor,
                    order_type='IMAGING',
                    title=title or img_title,
                    description=f"Orden de Imagen #{order_number}. Estudios: {img_title}",
                    notes=notes,
                    valid_until=valid_until_date,
                )

                PatientNotification.objects.create(
                    patient=patient,
                    title="Nueva Orden de Imagen",
                    message=f"Dr. {doctor_name} te ha ordenado estudios de imagen: {img_title}",
                    notification_type="ORDER",
                )

                created_orders.append({'type': 'IMAGING', 'order_id': order.id, 'lab_order_id': img_order.id})

        # Return if any orders were created
        if created_orders:
            if len(created_orders) == 1:
                return JsonResponse({
                    'success': True,
                    'order_id': created_orders[0]['order_id'],
                    'lab_order_id': created_orders[0]['lab_order_id'],
                    'message': f"Orden de {'laboratorio' if created_orders[0]['type'] == 'LAB' else 'imagen'} creada exitosamente"
                })
            else:
                return JsonResponse({
                    'success': True,
                    'orders': created_orders,
                    'message': f'{len(created_orders)} ordenes creadas exitosamente (Laboratorio e Imagen)'
                })

        # If no exams were selected, handle other order types
        if order_type not in ['LAB', 'IMAGING'] or (not lab_exam_ids and not imaging_exam_ids):
            # Standard order (REFERRAL, THERAPY, OTHER)
            # Auto-generate title for REFERRAL if not provided
            if order_type == 'REFERRAL':
                if not title and referral_specialty:
                    title = f"Referencia a {referral_specialty}"
                # Include referral reason in description
                if referral_reason:
                    description = f"Motivo: {referral_reason}\nUrgencia: {referral_urgency}\n\n{description}".strip()

            if not title:
                return JsonResponse({'success': False, 'error': 'Título requerido'}, status=400)

            # Convert therapy_sessions and therapy_duration to integers if provided
            therapy_sessions_int = int(therapy_sessions) if therapy_sessions else None
            therapy_duration_int = int(therapy_duration) if therapy_duration else None

            order = ConsultationOrder.objects.create(
                patient=patient,
                doctor=doctor,
                order_type=order_type,
                title=title,
                description=description,
                notes=notes,
                referral_specialty=referral_specialty,
                valid_until=valid_until_date,
                therapy_type=therapy_type,
                therapy_sessions=therapy_sessions_int,
                therapy_frequency=therapy_frequency,
                therapy_duration=therapy_duration_int,
                therapy_objectives=therapy_objectives,
                therapy_precautions=therapy_precautions,
            )

            # Notificar al paciente
            doctor_name = f"{doctor.user.first_name} {doctor.user.last_name}" if doctor.user else "Tu médico"
            notification_title = "Nueva Orden Médica"
            notification_message = f"Dr. {doctor_name} te ha enviado una orden: {title}"

            if order_type == 'REFERRAL':
                notification_title = "Nueva Referencia a Especialista"
                notification_message = f"Dr. {doctor_name} te ha referido a {referral_specialty}"

            PatientNotification.objects.create(
                patient=patient,
                title=notification_title,
                message=notification_message,
                notification_type="ORDER",
            )

            return JsonResponse({
                'success': True,
                'order_id': order.id,
                'message': 'Orden creada exitosamente'
            })

    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


def doctor_waiting_room(request):
    """Doctor waiting room view - patients waiting to be attended."""
    context, response = require_doctor_access(request)
    if response:
        return response

    from ui.models import WaitingQueueTicket
    from django.utils import timezone

    TicketStatus = WaitingQueueTicket.TicketStatus

    context['active_nav'] = 'waiting_room'
    context['title'] = 'Sala de Espera'

    # Obtener el doctor actual
    doctor = context.get('doctor')

    waiting_patients = []
    calling_patient = None

    if doctor:
        today = timezone.now().date()

        # Obtener tickets asignados a este doctor que están esperando o siendo llamados
        tickets = WaitingQueueTicket.objects.filter(
            assigned_doctor=doctor,
            date=today,
            status__in=[TicketStatus.COMPLETED, TicketStatus.DOCTOR_CALLING]
        ).select_related('patient').order_by('completed_at')

        for ticket in tickets:
            wait_time = None
            if ticket.completed_at:
                delta = timezone.now() - ticket.completed_at
                wait_time = int(delta.total_seconds() // 60)

            waiting_patients.append({
                'id': ticket.id,
                'ticket_number': ticket.doctor_ticket_number or ticket.ticket_number,
                'patient_name': ticket.patient.full_name if ticket.patient else ticket.patient_name,
                'patient_cedula': ticket.patient.identity_document if ticket.patient else ticket.patient_cedula,
                'patient_id': ticket.patient.id if ticket.patient else None,
                'is_new': not ticket.is_registered,
                'wait_time': wait_time,
                'arrived_at': ticket.completed_at,
                'notes': ticket.notes,
                'status': ticket.status,
                'is_calling': ticket.status == TicketStatus.DOCTOR_CALLING,
            })

        # Verificar si hay un paciente en consulta activa
        active_consultation = WaitingQueueTicket.objects.filter(
            assigned_doctor=doctor,
            date=today,
            status=TicketStatus.IN_CONSULTATION
        ).select_related('patient').first()

        if active_consultation:
            context['active_consultation'] = {
                'ticket_id': active_consultation.id,
                'ticket_number': active_consultation.doctor_ticket_number or active_consultation.ticket_number,
                'patient_name': active_consultation.patient.full_name if active_consultation.patient else active_consultation.patient_name,
                'patient_id': active_consultation.patient.id if active_consultation.patient else None,
                'started_at': active_consultation.consultation_started_at,
            }

    context['waiting_patients'] = waiting_patients
    context['waiting_count'] = len(waiting_patients)

    return render(request, "doctor/waiting_room.html", context)


@login_required(login_url="/")
def doctor_consultation_active(request):
    """Vista de consulta activa - para registrar historia clínica durante la consulta."""
    from ui.models import WaitingQueueTicket, MedicalExam, LabOrder, LabOrderStatus, Prescription, GeneralSettings
    from records.models import MedicalRecord, MedicalRecordStatus
    from appointments.models import Appointment, AppointmentStatus

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')
    if not doctor:
        messages.error(request, "Doctor no encontrado")
        return redirect("doctor-waiting-room")

    today = timezone.now().date()
    TicketStatus = WaitingQueueTicket.TicketStatus

    # Obtener la consulta activa
    active_ticket = WaitingQueueTicket.objects.filter(
        assigned_doctor=doctor,
        date=today,
        status=TicketStatus.IN_CONSULTATION
    ).select_related('patient').first()

    if not active_ticket:
        messages.warning(request, "No hay una consulta activa. Inicie una consulta desde la sala de espera.")
        return redirect("doctor-waiting-room")

    patient = active_ticket.patient
    if not patient:
        messages.error(request, "El paciente no está registrado en el sistema")
        return redirect("doctor-waiting-room")

    # Obtener o crear el registro médico para esta consulta
    medical_record, created = MedicalRecord.objects.get_or_create(
        waiting_ticket=active_ticket,
        defaults={
            'patient': patient,
            'doctor': doctor,
            'created_by': request.user,
            'status': MedicalRecordStatus.OPEN,
        }
    )

    # Obtener cita asociada si existe
    appointment = Appointment.objects.filter(
        patient=patient,
        doctor=doctor,
        start_at__date=today,
        status__in=[AppointmentStatus.CONFIRMED, AppointmentStatus.IN_PROGRESS]
    ).first()

    if appointment and not medical_record.appointment:
        medical_record.appointment = appointment
        medical_record.save()

    # Obtener prescripciones y órdenes de esta consulta (excluir canceladas)
    prescriptions = Prescription.objects.filter(
        patient=patient,
        doctor=doctor,
        date=today,
        is_active=True  # Excluir prescripciones canceladas
    ).prefetch_related('medications').order_by('-created_at')

    lab_orders = LabOrder.objects.filter(
        patient=patient,
        ordered_at__date=today
    ).exclude(
        status=LabOrderStatus.CANCELLED
    ).select_related('exam').prefetch_related('items__exam').order_by('-ordered_at')

    # Obtener catálogo de exámenes para crear órdenes
    exams = MedicalExam.objects.filter(is_active=True).order_by('category', 'name')

    # Calcular duración de la consulta
    duration_minutes = 0
    if active_ticket.consultation_started_at:
        delta = timezone.now() - active_ticket.consultation_started_at
        duration_minutes = int(delta.total_seconds() // 60)

    # Historial del paciente
    patient_history = MedicalRecord.objects.filter(
        patient=patient,
        status=MedicalRecordStatus.CLOSED
    ).exclude(id=medical_record.id).order_by('-created_at')[:5]

    # Cargar configuración del hospital
    clinic_settings = GeneralSettings.load()

    context.update({
        'active_nav': 'waiting_room',
        'title': 'Consulta Activa',
        'active_ticket': active_ticket,
        'patient': patient,
        'medical_record': medical_record,
        'appointment': appointment,
        'prescriptions': prescriptions,
        'lab_orders': lab_orders,
        'exams': exams,
        'duration_minutes': duration_minutes,
        'patient_history': patient_history,
        'is_record_open': medical_record.is_open,
        'clinic_settings': clinic_settings,
    })

    return render(request, "doctor/consultation_active.html", context)


@login_required(login_url="/")
def doctor_hospitalized(request):
    """Doctor Tratante view - ONLY patients where this doctor is attending_doctor."""
    from rooms.models import RoomAllotment
    from patients.models import HospitalOrder, HospitalOrderStatus

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')

    # Floor-only doctors (without surgical privileges) cannot access this section
    is_floor_only = context.get('has_floor_shift') and not (doctor and doctor.has_surgical_privileges)
    if is_floor_only and not context.get('has_hospitalized_patients'):
        messages.info(request, "Eres médico de piso. Usa 'Pacientes de Piso' para ver tus pacientes asignados.")
        return redirect('doctor-dashboard')

    if not doctor:
        context['active_nav'] = 'hospitalized'
        context['title'] = 'Mis Pacientes Hospitalizados'
        context['allotments'] = []
        return render(request, "doctor/hospitalized.html", context)

    # ONLY patients where this doctor is the attending (tratante)
    allotments = RoomAllotment.objects.filter(
        status='ACTIVE',
        attending_doctor=doctor
    ).select_related(
        'patient', 'room', 'department', 'attending_doctor', 'attending_doctor__user',
        'floor_doctor', 'floor_doctor__user'
    ).order_by('room__room_number')

    # Count pending orders for each allotment
    allotments_list = list(allotments)
    patient_ids = [a.patient_id for a in allotments_list]
    pending_counts = {}
    if patient_ids:
        from django.db.models import Count
        pending_orders = HospitalOrder.objects.filter(
            patient_id__in=patient_ids,
            status=HospitalOrderStatus.PENDING
        ).values('patient_id').annotate(count=Count('id'))
        for po in pending_orders:
            pending_counts[po['patient_id']] = po['count']

    for allotment in allotments_list:
        allotment.pending_orders = pending_counts.get(allotment.patient_id, 0)

    context['active_nav'] = 'hospitalized'
    context['title'] = 'Mis Pacientes Hospitalizados'
    context['allotments'] = allotments_list
    context['is_attending'] = True  # Flag for template

    return render(request, "doctor/hospitalized.html", context)


@login_required(login_url="/")
def doctor_floor_patients(request):
    """Doctor de Piso view - patients where this doctor is floor_doctor."""
    from rooms.models import RoomAllotment
    from patients.models import HospitalOrder, HospitalOrderStatus

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')

    # Only doctors with floor shifts can access this section
    if not context.get('has_floor_shift'):
        messages.warning(request, "No tienes turnos de guardia asignados. No puedes acceder a pacientes de piso.")
        return redirect('doctor-dashboard')

    if not doctor:
        context['active_nav'] = 'floor'
        context['title'] = 'Pacientes del Piso'
        context['allotments'] = []
        return render(request, "doctor/floor_patients.html", context)

    # ONLY patients where this doctor is the floor doctor (hospitalista)
    allotments = RoomAllotment.objects.filter(
        status='ACTIVE',
        floor_doctor=doctor
    ).select_related(
        'patient', 'room', 'department', 'attending_doctor', 'attending_doctor__user',
        'floor_doctor', 'floor_doctor__user'
    ).order_by('department__name', 'room__room_number')

    # Count pending orders for each allotment
    allotments_list = list(allotments)
    patient_ids = [a.patient_id for a in allotments_list]
    pending_counts = {}
    if patient_ids:
        from django.db.models import Count
        pending_orders = HospitalOrder.objects.filter(
            patient_id__in=patient_ids,
            status=HospitalOrderStatus.PENDING
        ).values('patient_id').annotate(count=Count('id'))
        for po in pending_orders:
            pending_counts[po['patient_id']] = po['count']

    for allotment in allotments_list:
        allotment.pending_orders = pending_counts.get(allotment.patient_id, 0)

    # Group by department/floor
    departments = {}
    for allotment in allotments_list:
        dept_name = allotment.department.name if allotment.department else 'Sin Departamento'
        if dept_name not in departments:
            departments[dept_name] = []
        departments[dept_name].append(allotment)

    context['active_nav'] = 'floor'
    context['title'] = 'Pacientes del Piso'
    context['allotments'] = allotments_list
    context['departments'] = departments
    context['is_floor_doctor'] = True

    return render(request, "doctor/floor_patients.html", context)


@login_required(login_url="/")
def doctor_hospitalized_detail(request, allotment_id):
    """Doctor view for single hospitalized patient with orders."""
    from rooms.models import RoomAllotment
    from patients.models import HospitalOrder, HospitalOrderType, HospitalOrderStatus, HospitalOrderPriority, NursingNote
    from ui.models import DoctorNote

    context, response = require_doctor_access(request)
    if response:
        return response

    doctor = context.get('doctor')

    try:
        allotment = RoomAllotment.objects.select_related(
            'patient', 'room', 'department',
            'attending_doctor', 'attending_doctor__user',
            'floor_doctor', 'floor_doctor__user'
        ).get(id=allotment_id)
    except RoomAllotment.DoesNotExist:
        from django.http import Http404
        raise Http404("Paciente hospitalizado no encontrado")

    # Determine doctor's role for this patient
    is_attending = doctor and allotment.attending_doctor_id == doctor.id
    is_floor_doctor = doctor and allotment.floor_doctor_id == doctor.id

    # Permissions based on role
    can_create_orders = is_attending  # Only attending can create orders
    can_adjust_orders = is_attending or is_floor_doctor  # Both can adjust
    can_discharge = is_attending  # Only attending can discharge
    can_schedule_surgery = is_attending  # Only attending can schedule surgery
    can_write_evolution = is_attending or is_floor_doctor  # Both can write evolutions

    # Get orders for this patient
    orders = HospitalOrder.objects.filter(
        patient=allotment.patient
    ).select_related('doctor', 'doctor__user', 'completed_by').order_by('-created_at')

    # Group orders by type
    medication_orders = orders.filter(order_type=HospitalOrderType.MEDICATION)
    lab_orders = orders.filter(order_type=HospitalOrderType.LAB)
    imaging_orders = orders.filter(order_type=HospitalOrderType.IMAGING)
    therapy_orders = orders.filter(order_type__in=[
        HospitalOrderType.THERAPY, HospitalOrderType.PSYCHOLOGY,
        HospitalOrderType.NUTRITION, HospitalOrderType.RESPIRATORY
    ])
    interconsult_orders = orders.filter(order_type__in=[
        HospitalOrderType.INTERCONSULT, 'REFERRAL',
        HospitalOrderType.THERAPY, HospitalOrderType.PSYCHOLOGY,
        HospitalOrderType.NUTRITION, HospitalOrderType.RESPIRATORY,
        HospitalOrderType.OTHER
    ])
    other_orders = orders.exclude(order_type__in=[
        HospitalOrderType.MEDICATION, HospitalOrderType.LAB,
        HospitalOrderType.IMAGING, HospitalOrderType.THERAPY,
        HospitalOrderType.PSYCHOLOGY, HospitalOrderType.NUTRITION,
        HospitalOrderType.RESPIRATORY, HospitalOrderType.INTERCONSULT
    ])

    # Get clinical evolutions/notes
    evolutions = DoctorNote.objects.filter(
        patient=allotment.patient
    ).select_related('doctor', 'doctor__user').order_by('-created_at')[:20]

    # Get nursing notes
    nursing_notes = NursingNote.objects.filter(
        patient=allotment.patient
    ).select_related('nurse').order_by('-created_at')[:10]

    # Get surgeries
    from surgery.models import Surgery
    surgeries = Surgery.objects.filter(
        patient=allotment.patient
    ).select_related('surgeon', 'surgeon__user').order_by('-scheduled_date')[:10]

    # Get prescriptions for this hospitalization
    from ui.models import Prescription
    prescriptions = Prescription.objects.filter(
        patient=allotment.patient,
        room_allotment=allotment
    ).prefetch_related('medications').select_related('doctor', 'doctor__user').order_by('-created_at')[:20]

    # Calculate days hospitalized
    from django.utils import timezone
    days_hospitalized = (timezone.now() - allotment.allotment_date).days

    # Determine which nav to highlight based on referrer
    referer = request.META.get('HTTP_REFERER', '')
    if '/piso/' in referer:
        context['active_nav'] = 'floor'
    else:
        context['active_nav'] = 'hospitalized'

    context['title'] = f'{allotment.patient.first_name} {allotment.patient.last_name}'
    context['allotment'] = allotment
    context['patient'] = allotment.patient
    context['orders'] = orders
    context['medication_orders'] = medication_orders
    context['lab_orders'] = lab_orders
    context['imaging_orders'] = imaging_orders
    context['therapy_orders'] = therapy_orders
    context['interconsult_orders'] = interconsult_orders
    context['other_orders'] = other_orders
    context['evolutions'] = evolutions
    context['nursing_notes'] = nursing_notes
    context['surgeries'] = surgeries
    context['prescriptions'] = prescriptions
    context['days_hospitalized'] = days_hospitalized
    context['order_types'] = HospitalOrderType.choices
    context['order_priorities'] = HospitalOrderPriority.choices
    # Permissions
    context['is_attending'] = is_attending
    context['is_floor_doctor'] = is_floor_doctor
    context['can_create_orders'] = can_create_orders
    context['can_adjust_orders'] = can_adjust_orders
    context['can_discharge'] = can_discharge
    context['can_schedule_surgery'] = can_schedule_surgery
    context['can_write_evolution'] = can_write_evolution

    return render(request, "doctor/hospitalized_detail.html", context)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_create_hospital_order(request):
    """API to create hospital orders for hospitalized patients."""
    import json
    from patients.models import Patient, HospitalOrder, HospitalOrderType, HospitalOrderPriority

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Datos invalidos'}, status=400)

    patient_id = data.get('patient_id')
    order_type = data.get('order_type')
    priority = data.get('priority', 'ROUTINE')
    title = data.get('title', '')
    description = data.get('description', '')
    notes = data.get('notes', '')
    diagnosis = data.get('diagnosis', '')

    if not patient_id or not order_type:
        return JsonResponse({'success': False, 'error': 'Faltan campos requeridos'}, status=400)

    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

    # Create the order
    order = HospitalOrder(
        patient=patient,
        doctor=doctor,
        order_type=order_type,
        priority=priority,
        title=title,
        description=description,
        notes=notes,
    )
    # Store diagnosis in clinical_indication (shared field)
    if diagnosis:
        order.clinical_indication = diagnosis

    # Set type-specific fields
    if order_type == HospitalOrderType.MEDICATION:
        order.medication_name = data.get('medication_name', '')
        order.medication_dosage = data.get('medication_dosage', '')
        order.medication_route = data.get('medication_route', '')
        order.medication_frequency = data.get('medication_frequency', '')
        order.medication_duration = data.get('medication_duration', '')
        if not order.title:
            order.title = f"{order.medication_name} {order.medication_dosage}"

    elif order_type in [HospitalOrderType.THERAPY, HospitalOrderType.PSYCHOLOGY,
                        HospitalOrderType.NUTRITION, HospitalOrderType.RESPIRATORY]:
        order.specialty = data.get('therapy_type', data.get('specialty', ''))
        order.sessions = data.get('sessions')
        order.frequency = data.get('frequency', '')
        order.objectives = data.get('objectives', '')
        if not order.title and order.specialty:
            order.title = f"Terapia - {order.specialty}"

    elif order_type in [HospitalOrderType.LAB, HospitalOrderType.IMAGING, HospitalOrderType.SAMPLE]:
        # Support exam catalog: exam_names is a comma-separated string of exam names
        exam_names = data.get('exam_names', data.get('exam_type', ''))
        order.exam_type = exam_names
        order.body_part = data.get('body_part', '')
        if not order.clinical_indication:
            order.clinical_indication = data.get('clinical_indication', '')
        if not order.title:
            order.title = exam_names[:200] if exam_names else order_type

    elif order_type == HospitalOrderType.INTERCONSULT or order_type == 'REFERRAL':
        order.specialty = data.get('specialty', '')
        if data.get('referral_reason'):
            order.description = data.get('referral_reason', '')
        if not order.title:
            order.title = f"Referencia - {order.specialty}" if order.specialty else "Referencia"

    order.save()

    return JsonResponse({
        'success': True,
        'order_id': order.id,
        'order_number': order.order_number
    })


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_create_evolution(request):
    """API to create clinical evolution/note for a patient."""
    import json
    from ui.models import DoctorNote
    from patients.models import Patient

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Datos invalidos'}, status=400)

    patient_id = data.get('patient_id')
    note_type = data.get('note_type', 'EVOLUTION')
    content = data.get('content', '')

    if not patient_id or not content:
        return JsonResponse({'success': False, 'error': 'Faltan campos requeridos'}, status=400)

    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

    note = DoctorNote.objects.create(
        patient=patient,
        doctor=doctor,
        note_type=note_type.lower() if note_type else 'evolucion',
        content=content
    )

    return JsonResponse({
        'success': True,
        'note_id': note.id
    })


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_discharge_patient(request):
    """API to discharge a hospitalized patient."""
    import json
    from rooms.models import RoomAllotment, AllotmentStatus

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Datos invalidos'}, status=400)

    allotment_id = data.get('allotment_id')
    if not allotment_id:
        return JsonResponse({'success': False, 'error': 'Falta ID de asignacion'}, status=400)

    try:
        allotment = RoomAllotment.objects.select_related('room', 'patient').get(id=allotment_id)
    except RoomAllotment.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Asignacion no encontrada'}, status=404)

    # Only attending doctor can discharge
    if allotment.attending_doctor_id != doctor.id:
        return JsonResponse({'success': False, 'error': 'Solo el medico tratante puede dar de alta'}, status=403)

    if allotment.status != AllotmentStatus.ACTIVE:
        return JsonResponse({'success': False, 'error': 'El paciente ya no esta hospitalizado'}, status=400)

    # Discharge the patient
    allotment.discharge(user=request.user)

    return JsonResponse({
        'success': True,
        'message': 'Paciente dado de alta exitosamente'
    })


def doctor_login(request):
    """Redirige al login principal."""
    return redirect("/")


def doctor_logout(request):
    """Doctor logout - redirige al login principal."""
    logout(request)
    return redirect("/")


# ============ DOCTOR CONSULTATION APIs ============

@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_start_consultation(request, ticket_id):
    """Start consultation with a patient. Changes ticket status to IN_CONSULTATION."""
    from ui.models import WaitingQueueTicket
    from django.utils import timezone

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        ticket = WaitingQueueTicket.objects.select_related('patient').get(
            id=ticket_id,
            assigned_doctor=doctor
        )

        TicketStatus = WaitingQueueTicket.TicketStatus

        # Verificar que el ticket está en estado válido para iniciar consulta
        if ticket.status not in [TicketStatus.COMPLETED, TicketStatus.DOCTOR_CALLING]:
            return JsonResponse({
                'success': False,
                'error': f'No se puede iniciar consulta. Estado actual: {ticket.get_status_display()}'
            }, status=400)

        # Verificar que no hay otra consulta activa con este doctor
        active_consultation = WaitingQueueTicket.objects.filter(
            assigned_doctor=doctor,
            status=TicketStatus.IN_CONSULTATION,
            date=timezone.now().date()
        ).exclude(id=ticket_id).first()

        if active_consultation:
            patient_name = active_consultation.patient.full_name if active_consultation.patient else active_consultation.patient_name
            return JsonResponse({
                'success': False,
                'error': f'Ya tiene una consulta activa con {patient_name}. Debe finalizarla primero.'
            }, status=400)

        # Iniciar consulta
        ticket.status = TicketStatus.IN_CONSULTATION
        ticket.consultation_started_at = timezone.now()
        ticket.save()

        patient_data = None
        if ticket.patient:
            patient_data = {
                'id': ticket.patient.id,
                'name': ticket.patient.full_name,
                'cedula': ticket.patient.identity_document,
                'age': ticket.patient.age,
            }

        return JsonResponse({
            'success': True,
            'message': 'Consulta iniciada',
            'ticket_id': ticket.id,
            'ticket_number': ticket.doctor_ticket_number or ticket.ticket_number,
            'patient': patient_data,
            'started_at': ticket.consultation_started_at.isoformat()
        })

    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_end_consultation(request, ticket_id):
    """End consultation with a patient. Changes ticket status to DISCHARGED."""
    from ui.models import WaitingQueueTicket
    from django.utils import timezone

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        ticket = WaitingQueueTicket.objects.select_related('patient').get(
            id=ticket_id,
            assigned_doctor=doctor
        )

        TicketStatus = WaitingQueueTicket.TicketStatus

        # Verificar que el ticket está en consulta
        if ticket.status != TicketStatus.IN_CONSULTATION:
            return JsonResponse({
                'success': False,
                'error': f'El paciente no está en consulta. Estado: {ticket.get_status_display()}'
            }, status=400)

        # Finalizar consulta
        ticket.status = TicketStatus.DISCHARGED
        ticket.consultation_ended_at = timezone.now()
        ticket.save()

        # Marcar cita del paciente como ATTENDED si tiene una para hoy con este doctor
        from appointments.models import Appointment, AppointmentStatus
        today = timezone.now().date()
        patient_appointments = Appointment.objects.filter(
            patient=ticket.patient,
            doctor=doctor,
            start_at__date=today,
            status__in=[AppointmentStatus.CONFIRMED, AppointmentStatus.IN_PROGRESS, AppointmentStatus.PENDING]
        )
        for appt in patient_appointments:
            appt.status = AppointmentStatus.ATTENDED
            appt.save(update_fields=['status', 'updated_at'])

        # Calcular duración de la consulta
        duration_minutes = None
        if ticket.consultation_started_at:
            delta = ticket.consultation_ended_at - ticket.consultation_started_at
            duration_minutes = int(delta.total_seconds() // 60)

        return JsonResponse({
            'success': True,
            'message': 'Consulta finalizada',
            'ticket_id': ticket.id,
            'duration_minutes': duration_minutes
        })

    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["GET"])
def api_doctor_active_consultation(request):
    """Get the current active consultation for the doctor."""
    from ui.models import WaitingQueueTicket
    from django.utils import timezone

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    today = timezone.now().date()
    TicketStatus = WaitingQueueTicket.TicketStatus

    active_ticket = WaitingQueueTicket.objects.filter(
        assigned_doctor=doctor,
        status=TicketStatus.IN_CONSULTATION,
        date=today
    ).select_related('patient').first()

    if not active_ticket:
        return JsonResponse({
            'success': True,
            'has_active_consultation': False,
            'consultation': None
        })

    patient_data = None
    if active_ticket.patient:
        patient_data = {
            'id': active_ticket.patient.id,
            'name': active_ticket.patient.full_name,
            'cedula': active_ticket.patient.identity_document,
            'age': active_ticket.patient.age,
            'blood_type': active_ticket.patient.blood_type,
            'allergy_notes': active_ticket.patient.allergy_notes,
        }

    duration_minutes = None
    if active_ticket.consultation_started_at:
        delta = timezone.now() - active_ticket.consultation_started_at
        duration_minutes = int(delta.total_seconds() // 60)

    return JsonResponse({
        'success': True,
        'has_active_consultation': True,
        'consultation': {
            'ticket_id': active_ticket.id,
            'ticket_number': active_ticket.doctor_ticket_number or active_ticket.ticket_number,
            'patient': patient_data,
            'started_at': active_ticket.consultation_started_at.isoformat() if active_ticket.consultation_started_at else None,
            'duration_minutes': duration_minutes
        }
    })


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_call_patient(request, ticket_id):
    """Doctor calls a patient from the waiting room."""
    from ui.models import WaitingQueueTicket
    from django.utils import timezone

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        ticket = WaitingQueueTicket.objects.select_related('patient').get(
            id=ticket_id,
            assigned_doctor=doctor
        )

        TicketStatus = WaitingQueueTicket.TicketStatus

        # Verificar estado válido - permite llamar si está COMPLETED o ya está DOCTOR_CALLING (rellamar)
        if ticket.status not in [TicketStatus.COMPLETED, TicketStatus.DOCTOR_CALLING]:
            return JsonResponse({
                'success': False,
                'error': f'No se puede llamar al paciente. Estado: {ticket.get_status_display()}'
            }, status=400)

        # Cambiar a DOCTOR_CALLING (o actualizar timestamp si ya está llamando)
        ticket.status = TicketStatus.DOCTOR_CALLING
        ticket.doctor_called_at = timezone.now()
        ticket.save()

        # Notificacion para el paciente (aparece en la app)
        if ticket.patient_id:
            try:
                from patients.models import PatientNotification
                num = ticket.doctor_ticket_number or ticket.ticket_number
                extra = []
                if ticket.assigned_room_id:
                    extra.append(getattr(ticket.assigned_room, 'name', '') or '')
                msg = f'Tu turno {num} está siendo llamado por el doctor.'
                if any(extra):
                    msg += ' ' + ' · '.join([e for e in extra if e])
                PatientNotification.objects.create(
                    patient_id=ticket.patient_id,
                    title='👨‍⚕️ El doctor te está llamando',
                    message=msg,
                    notification_type='system',
                    data={'type': 'DOCTOR_CALLING', 'ticket': num},
                )
            except Exception:
                pass

        return JsonResponse({
            'success': True,
            'message': 'Paciente llamado',
            'ticket_id': ticket.id,
            'ticket_number': ticket.doctor_ticket_number or ticket.ticket_number,
            'patient_name': ticket.patient.full_name if ticket.patient else ticket.patient_name
        })

    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_stop_call(request, ticket_id):
    """Doctor stops calling a patient - returns to waiting state."""
    from ui.models import WaitingQueueTicket

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        ticket = WaitingQueueTicket.objects.select_related('patient').get(
            id=ticket_id,
            assigned_doctor=doctor
        )

        TicketStatus = WaitingQueueTicket.TicketStatus

        # Only allow stopping call if currently calling
        if ticket.status != TicketStatus.DOCTOR_CALLING:
            return JsonResponse({
                'success': False,
                'error': f'El paciente no esta siendo llamado. Estado: {ticket.get_status_display()}'
            }, status=400)

        # Return to COMPLETED (waiting for doctor)
        ticket.status = TicketStatus.COMPLETED
        ticket.doctor_called_at = None
        ticket.save()

        return JsonResponse({
            'success': True,
            'message': 'Dejó de llamar al paciente',
            'ticket_id': ticket.id,
            'patient_name': ticket.patient.full_name if ticket.patient else ticket.patient_name
        })

    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_save_medical_record(request, record_id):
    """Save medical record data during consultation."""
    from records.models import MedicalRecord, MedicalRecordStatus
    import json

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        record = MedicalRecord.objects.get(id=record_id, doctor=doctor)

        if record.status != MedicalRecordStatus.OPEN:
            return JsonResponse({
                'success': False,
                'error': 'La historia clínica ya está cerrada y no puede modificarse'
            }, status=400)

        data = json.loads(request.body)

        # Actualizar campos
        record.chief_complaint = data.get('chief_complaint', record.chief_complaint)
        record.symptoms = data.get('symptoms', record.symptoms)
        record.physical_exam = data.get('physical_exam', record.physical_exam)
        record.diagnosis = data.get('diagnosis', record.diagnosis)
        record.treatment = data.get('treatment', record.treatment)
        record.clinical_notes = data.get('clinical_notes', record.clinical_notes)
        record.save()

        return JsonResponse({
            'success': True,
            'message': 'Historia clínica guardada',
            'record_id': record.id
        })

    except MedicalRecord.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Historia no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_close_medical_record(request, record_id):
    """Close medical record (required before ending consultation)."""
    from records.models import MedicalRecord, MedicalRecordStatus
    import json

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        record = MedicalRecord.objects.get(id=record_id, doctor=doctor)

        if record.status == MedicalRecordStatus.CLOSED:
            return JsonResponse({
                'success': True,
                'message': 'La historia ya estaba cerrada',
                'already_closed': True
            })

        # Validar campos mínimos requeridos
        if not record.chief_complaint:
            return JsonResponse({
                'success': False,
                'error': 'Debe ingresar el motivo de consulta antes de cerrar la historia'
            }, status=400)

        if not record.diagnosis:
            return JsonResponse({
                'success': False,
                'error': 'Debe ingresar un diagnóstico antes de cerrar la historia'
            }, status=400)

        record.close_record()

        return JsonResponse({
            'success': True,
            'message': 'Historia clínica cerrada exitosamente',
            'record_id': record.id,
            'closed_at': record.closed_at.isoformat() if record.closed_at else None
        })

    except MedicalRecord.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Historia no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_create_lab_order(request):
    """Create a lab order with exams from the catalog."""
    from ui.models import MedicalExam, LabOrder, LabOrderItem, WaitingQueueTicket, ExamCategory
    from patients.models import Patient
    from records.models import MedicalRecord
    import json

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        data = json.loads(request.body)
        patient_id = data.get('patient_id')
        exam_ids = data.get('exam_ids', [])
        category = data.get('category', ExamCategory.LABORATORIO)
        priority = data.get('priority', 'NORMAL')
        notes = data.get('notes', '')

        if not patient_id:
            return JsonResponse({'success': False, 'error': 'Paciente requerido'}, status=400)

        if not exam_ids:
            return JsonResponse({'success': False, 'error': 'Seleccione al menos un examen'}, status=400)

        patient = Patient.objects.get(id=patient_id)

        # Verificar que el paciente está en consulta activa con este doctor
        today = timezone.now().date()
        active_ticket = WaitingQueueTicket.objects.filter(
            patient=patient,
            assigned_doctor=doctor,
            date=today,
            status=WaitingQueueTicket.TicketStatus.IN_CONSULTATION
        ).first()

        # Also check for emergency consultations
        if not active_ticket:
            from emergencies.models import EmergencyVisit, EmergencyVisitStatus
            active_ticket = EmergencyVisit.objects.filter(
                patient=patient,
                attending_doctor=doctor,
                status=EmergencyVisitStatus.IN_CONSULTATION
            ).first()

        if not active_ticket:
            return JsonResponse({
                'success': False,
                'error': 'El paciente no está en consulta activa'
            }, status=400)

        # Obtener los exámenes
        exams = MedicalExam.objects.filter(id__in=exam_ids, is_active=True)
        if not exams.exists():
            return JsonResponse({'success': False, 'error': 'Exámenes no válidos'}, status=400)

        # Obtener el medical_record y appointment de la consulta activa
        medical_record = None
        appointment = None
        if hasattr(active_ticket, 'medical_record'):
            medical_record = active_ticket.medical_record
        if active_ticket.appointment:
            appointment = active_ticket.appointment
            # Si no hay medical_record en el ticket, buscar en el appointment
            if not medical_record and hasattr(appointment, 'medical_record'):
                medical_record = appointment.medical_record

        # Crear la orden
        doctor_name = f"{doctor.user.first_name} {doctor.user.last_name}" if doctor.user else "Doctor"
        lab_order = LabOrder.objects.create(
            patient=patient,
            patient_name=patient.full_name,
            category=category,
            referring_doctor=doctor_name,
            priority=priority,
            notes=notes,
            created_by=request.user,
            medical_record=medical_record,
            appointment=appointment
        )

        # Agregar los items de la orden
        for exam in exams:
            LabOrderItem.objects.create(
                order=lab_order,
                exam=exam,
                quantity=1
            )

        return JsonResponse({
            'success': True,
            'message': 'Orden de laboratorio creada',
            'order_id': lab_order.id,
            'order_number': lab_order.order_number,
            'exam_count': exams.count()
        })

    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_cancel_lab_order(request, order_id):
    """Cancel a lab order. Only allowed during active consultation for today's orders."""
    from ui.models import LabOrder, WaitingQueueTicket

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        # Obtener la orden
        lab_order = LabOrder.objects.get(id=order_id)

        # Verificar que la orden fue creada hoy
        today = timezone.now().date()
        if lab_order.ordered_at.date() != today:
            return JsonResponse({
                'success': False,
                'error': 'Solo puede cancelar órdenes de hoy'
            }, status=400)

        # Verificar que el doctor tiene una consulta activa
        active_ticket = WaitingQueueTicket.objects.filter(
            assigned_doctor=doctor,
            date=today,
            status=WaitingQueueTicket.TicketStatus.IN_CONSULTATION
        ).first()

        # Also check for emergency consultations
        if not active_ticket:
            from emergencies.models import EmergencyVisit, EmergencyVisitStatus
            active_ticket = EmergencyVisit.objects.filter(
                attending_doctor=doctor,
                status=EmergencyVisitStatus.IN_CONSULTATION
            ).first()

        if not active_ticket:
            return JsonResponse({
                'success': False,
                'error': 'Debe tener una consulta activa para cancelar órdenes'
            }, status=400)

        # Verificar que la orden está en estado PENDING
        if lab_order.status != 'PENDING':
            return JsonResponse({
                'success': False,
                'error': 'Solo puede cancelar órdenes pendientes'
            }, status=400)

        # Verificar que la orden fue creada por este usuario/doctor
        if lab_order.created_by != request.user:
            return JsonResponse({
                'success': False,
                'error': 'Solo puede cancelar sus propias órdenes'
            }, status=400)

        # Cancelar la orden
        lab_order.status = 'CANCELLED'
        lab_order.save()

        return JsonResponse({
            'success': True,
            'message': f'Orden {lab_order.order_number} cancelada exitosamente'
        })

    except LabOrder.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Orden no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_cancel_prescription(request, prescription_id):
    """Cancel a prescription. Only allowed during active consultation for today's prescriptions."""
    from ui.models import Prescription, WaitingQueueTicket

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        # Obtener la prescripción
        prescription = Prescription.objects.get(id=prescription_id)

        # Verificar que la prescripción fue creada hoy
        today = timezone.now().date()
        if prescription.date != today:
            return JsonResponse({
                'success': False,
                'error': 'Solo puede cancelar prescripciones de hoy'
            }, status=400)

        # Verificar que el doctor tiene una consulta activa
        active_ticket = WaitingQueueTicket.objects.filter(
            assigned_doctor=doctor,
            date=today,
            status=WaitingQueueTicket.TicketStatus.IN_CONSULTATION
        ).first()

        # Also check for emergency consultations
        if not active_ticket:
            from emergencies.models import EmergencyVisit, EmergencyVisitStatus
            active_ticket = EmergencyVisit.objects.filter(
                attending_doctor=doctor,
                status=EmergencyVisitStatus.IN_CONSULTATION
            ).first()

        if not active_ticket:
            return JsonResponse({
                'success': False,
                'error': 'Debe tener una consulta activa para cancelar prescripciones'
            }, status=400)

        # Verificar que la prescripción fue creada por este doctor
        if prescription.doctor != doctor:
            return JsonResponse({
                'success': False,
                'error': 'Solo puede cancelar sus propias prescripciones'
            }, status=400)

        # Verificar que está activa
        if not prescription.is_active:
            return JsonResponse({
                'success': False,
                'error': 'Esta prescripción ya está cancelada'
            }, status=400)

        # Cancelar la prescripción
        prescription.is_active = False
        prescription.save()

        return JsonResponse({
            'success': True,
            'message': f'Prescripción {prescription.prescription_number} cancelada exitosamente'
        })

    except Prescription.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Prescripción no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
@require_http_methods(["POST"])
def api_doctor_suspend_hospital_prescription(request, prescription_id):
    """Suspend a prescription for a hospitalized patient. Allowed for the attending doctor."""
    from ui.models import Prescription
    from rooms.models import RoomAllotment

    context, response = require_doctor_access(request)
    if response:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    doctor = context.get('doctor')
    if not doctor:
        return JsonResponse({'success': False, 'error': 'Doctor no encontrado'}, status=404)

    try:
        prescription = Prescription.objects.get(id=prescription_id)

        if not prescription.is_active:
            return JsonResponse({'success': False, 'error': 'Esta prescripción ya está suspendida'}, status=400)

        # Verify requesting doctor is attending doctor of patient's active hospitalization
        allotment = RoomAllotment.objects.filter(
            patient=prescription.patient,
            is_active=True,
            attending_doctor=doctor
        ).first()

        if not allotment and prescription.doctor != doctor:
            return JsonResponse({
                'success': False,
                'error': 'Solo el médico tratante puede suspender esta prescripción'
            }, status=403)

        prescription.is_active = False
        prescription.save()

        return JsonResponse({
            'success': True,
            'message': f'Prescripción {prescription.prescription_number} suspendida'
        })

    except Prescription.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Prescripción no encontrada'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ============ ADMIN PROFILE & SUPPORT VIEWS ============

@staff_member_required
def admin_profile(request):
    """Admin user profile view."""
    from audit.models import AccessLog, ActivityLog
    from staff.models import MedicalStaff

    # Obtener o crear perfil de empleado para el admin
    staff_profile = None
    try:
        staff_profile = MedicalStaff.objects.select_related('job_position', 'job_position__department').get(user=request.user)
    except MedicalStaff.DoesNotExist:
        pass

    # Obtener actividad reciente del usuario
    access_logs = AccessLog.objects.filter(user=request.user).order_by('-created_at')[:10]
    activity_logs = ActivityLog.objects.filter(user=request.user).order_by('-created_at')[:10]

    # Combinar y ordenar logs
    recent_activity = []
    for log in access_logs:
        icon_type = 'login' if log.action == 'LOGIN' else ('failed' if log.action == 'FAILED' else 'logout')
        recent_activity.append({
            'type': icon_type,
            'title': log.get_action_display(),
            'description': f'IP: {log.ip_address or "Desconocida"}',
            'time': log.created_at,
        })
    action_labels = {
        'CREATE_PATIENT': 'Paciente registrado',
        'UPDATE_PATIENT': 'Paciente actualizado',
        'DELETE_PATIENT': 'Paciente eliminado',
        'CREATE_APPOINTMENT': 'Cita creada',
        'UPDATE_APPOINTMENT': 'Cita actualizada',
        'CANCEL_APPOINTMENT': 'Cita cancelada',
        'CREATE_CHARGE': 'Cargo creado',
        'UPDATE_CHARGE': 'Cargo actualizado',
        'CREATE_INVOICE': 'Factura creada',
        'UPDATE_INVOICE': 'Factura actualizada',
        'CREATE_INSURER': 'Aseguradora creada',
        'UPDATE_INSURER': 'Aseguradora actualizada',
        'CREATE_PRESCRIPTION': 'Receta creada',
        'UPDATE_PRESCRIPTION': 'Receta actualizada',
        'CREATE_LAB_ORDER': 'Orden de laboratorio creada',
        'UPDATE_LAB_ORDER': 'Orden de laboratorio actualizada',
        'CREATE_SURGERY': 'Cirugía programada',
        'UPDATE_SURGERY': 'Cirugía actualizada',
        'CREATE_ADMISSION': 'Admisión creada',
        'UPDATE_ADMISSION': 'Admisión actualizada',
        'UPDATE_PROFILE': 'Perfil actualizado',
        'CHANGE_PASSWORD': 'Contraseña cambiada',
    }
    for log in activity_logs:
        icon_type = 'profile' if 'profile' in log.action.lower() else ('password' if 'password' in log.action.lower() else 'security')
        label = action_labels.get(log.action, log.action.replace('_', ' ').title())
        recent_activity.append({
            'type': icon_type,
            'title': label,
            'description': log.details.get('description', ''),
            'time': log.created_at,
        })
    recent_activity.sort(key=lambda x: x['time'], reverse=True)
    recent_activity = recent_activity[:10]

    # Obtener último login
    last_login = AccessLog.objects.filter(user=request.user, action='LOGIN').order_by('-created_at').first()

    context = {
        'title': 'Profile',
        'active_nav': 'profile',
        'staff_profile': staff_profile,
        'recent_activity': recent_activity,
        'last_login': last_login,
    }
    return render(request, "admin/profile/index.html", context)


@staff_member_required
@require_http_methods(["POST"])
def admin_profile_update(request):
    """Update admin profile data."""
    import json
    from staff.models import MedicalStaff
    from audit.models import ActivityLog

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    user = request.user

    # Actualizar datos del usuario
    if 'first_name' in data:
        user.first_name = data['first_name']
    if 'last_name' in data:
        user.last_name = data['last_name']
    if 'email' in data:
        user.email = data['email']
    user.save()

    # Actualizar o crear perfil de empleado
    staff_profile, created = MedicalStaff.objects.get_or_create(
        user=user,
        defaults={
            'first_name': user.first_name,
            'last_name': user.last_name,
            'institutional_email': user.email,
            'is_admin_profile': True,
        }
    )

    if 'phone' in data:
        staff_profile.phone = data['phone']
    if 'city' in data:
        staff_profile.city = data['city']
    if 'country' in data:
        staff_profile.country = data['country']
    staff_profile.first_name = user.first_name
    staff_profile.last_name = user.last_name
    staff_profile.institutional_email = user.email
    staff_profile.save()

    # Registrar actividad
    ActivityLog.objects.create(
        user=user,
        action='PROFILE_UPDATE',
        entity_type='User',
        entity_id=user.id,
        details={'description': 'Perfil actualizado'},
        ip_address=request.META.get('REMOTE_ADDR'),
    )

    return JsonResponse({'success': True, 'message': 'Perfil actualizado correctamente'})


@staff_member_required
@require_http_methods(["POST"])
def admin_profile_photo(request):
    """Upload admin profile photo."""
    from staff.models import MedicalStaff
    from audit.models import ActivityLog

    if 'photo' not in request.FILES:
        return JsonResponse({'success': False, 'error': 'No se envió ninguna foto'}, status=400)

    photo = request.FILES['photo']
    user = request.user

    # Obtener o crear perfil de empleado
    staff_profile, created = MedicalStaff.objects.get_or_create(
        user=user,
        defaults={
            'first_name': user.first_name or 'Admin',
            'last_name': user.last_name or 'User',
            'institutional_email': user.email or f'{user.username}@hospital.local',
            'is_admin_profile': True,
        }
    )

    # Guardar foto
    staff_profile.photo = photo
    staff_profile.save()

    # Registrar actividad
    ActivityLog.objects.create(
        user=user,
        action='PHOTO_UPDATE',
        entity_type='User',
        entity_id=user.id,
        details={'description': 'Foto de perfil actualizada'},
        ip_address=request.META.get('REMOTE_ADDR'),
    )

    return JsonResponse({
        'success': True,
        'message': 'Foto actualizada correctamente',
        'photo_url': staff_profile.photo.url if staff_profile.photo else None
    })


@staff_member_required
@require_http_methods(["POST"])
def admin_profile_password(request):
    """Change admin password."""
    import json
    from django.contrib.auth import update_session_auth_hash
    from audit.models import ActivityLog

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    current_password = data.get('current_password', '')
    new_password = data.get('new_password', '')
    confirm_password = data.get('confirm_password', '')

    if not current_password or not new_password:
        return JsonResponse({'success': False, 'error': 'Todos los campos son requeridos'}, status=400)

    if new_password != confirm_password:
        return JsonResponse({'success': False, 'error': 'Las contraseñas no coinciden'}, status=400)

    if len(new_password) < 8:
        return JsonResponse({'success': False, 'error': 'La contraseña debe tener al menos 8 caracteres'}, status=400)

    user = request.user
    if not user.check_password(current_password):
        return JsonResponse({'success': False, 'error': 'Contraseña actual incorrecta'}, status=400)

    user.set_password(new_password)
    user.save()

    # Mantener la sesión activa después de cambiar la contraseña
    update_session_auth_hash(request, user)

    # Registrar actividad
    ActivityLog.objects.create(
        user=user,
        action='PASSWORD_CHANGE',
        entity_type='User',
        entity_id=user.id,
        details={'description': 'Contraseña cambiada'},
        ip_address=request.META.get('REMOTE_ADDR'),
    )

    return JsonResponse({'success': True, 'message': 'Contraseña cambiada correctamente'})


@staff_member_required
@require_http_methods(["POST"])
def admin_profile_security(request):
    """Update admin security settings."""
    import json
    from audit.models import ActivityLog

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    # Por ahora guardamos las preferencias en la sesión (en producción usar un modelo)
    request.session['security_2fa'] = data.get('two_factor', False)
    request.session['security_login_notifications'] = data.get('login_notifications', True)
    request.session['security_session_timeout'] = data.get('session_timeout', False)

    # Registrar actividad
    ActivityLog.objects.create(
        user=request.user,
        action='SECURITY_UPDATE',
        entity_type='User',
        entity_id=request.user.id,
        details={'description': 'Configuración de seguridad actualizada', 'settings': data},
        ip_address=request.META.get('REMOTE_ADDR'),
    )

    return JsonResponse({'success': True, 'message': 'Configuración de seguridad actualizada'})


@staff_member_required
@require_http_methods(["POST"])
def admin_profile_notifications(request):
    """Update admin notification preferences."""
    import json
    from audit.models import ActivityLog

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    # Guardar preferencias en la sesión (en producción usar un modelo)
    request.session['notif_security_alerts'] = data.get('security_alerts', True)
    request.session['notif_account_updates'] = data.get('account_updates', True)
    request.session['notif_newsletter'] = data.get('newsletter', False)
    request.session['notif_login_alerts'] = data.get('login_alerts', True)
    request.session['notif_critical_updates'] = data.get('critical_updates', True)
    request.session['notif_reminders'] = data.get('reminders', False)

    # Registrar actividad
    ActivityLog.objects.create(
        user=request.user,
        action='NOTIFICATIONS_UPDATE',
        entity_type='User',
        entity_id=request.user.id,
        details={'description': 'Preferencias de notificaciones actualizadas', 'settings': data},
        ip_address=request.META.get('REMOTE_ADDR'),
    )

    return JsonResponse({'success': True, 'message': 'Preferencias de notificaciones actualizadas'})


@staff_member_required
def admin_notifications(request):
    """Admin notifications center view."""
    from ui.models import Notification
    from django.utils import timezone
    from datetime import timedelta

    today = timezone.now().date()

    # Get notifications for current user
    user_notifications = Notification.objects.filter(user=request.user)

    # Separate by read status and date
    notifications_unread = user_notifications.filter(is_read=False)
    notifications_today = user_notifications.filter(
        created_at__date=today,
        is_read=True
    )
    notifications_earlier = user_notifications.filter(
        created_at__date__lt=today,
        is_read=True
    )

    context = {
        'title': 'Notifications',
        'active_nav': 'notifications',
        'notifications_unread': notifications_unread,
        'notifications_today': notifications_today,
        'notifications_earlier': notifications_earlier,
        'notifications_unread_count': notifications_unread.count(),
    }
    return render(request, "admin/notifications/index.html", context)


@staff_member_required
@require_POST
def mark_notification_read(request, notification_id):
    """Mark a single notification as read."""
    from ui.models import Notification

    try:
        notification = Notification.objects.get(id=notification_id, user=request.user)
        notification.is_read = True
        notification.save()
        return JsonResponse({'success': True})
    except Notification.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Notification not found'}, status=404)


@staff_member_required
@require_POST
def mark_all_notifications_read(request):
    """Mark all notifications as read for the current user."""
    from ui.models import Notification

    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return JsonResponse({'success': True})


@staff_member_required
def get_notifications_dropdown(request):
    """Get recent notifications for the dropdown."""
    from ui.models import Notification
    from django.utils import timezone

    notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:5]
    unread_count = Notification.objects.filter(user=request.user, is_read=False).count()

    notif_list = []
    for n in notifications:
        # Calculate time ago
        delta = timezone.now() - n.created_at
        if delta.seconds < 60:
            time_ago = "Ahora"
        elif delta.seconds < 3600:
            time_ago = f"{delta.seconds // 60} min"
        elif delta.days == 0:
            time_ago = f"{delta.seconds // 3600} hora{'s' if delta.seconds // 3600 > 1 else ''}"
        else:
            time_ago = f"{delta.days} día{'s' if delta.days > 1 else ''}"

        notif_list.append({
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'type': n.notification_type,
            'icon': n.icon,
            'link': n.link,
            'is_read': n.is_read,
            'time_ago': time_ago
        })

    return JsonResponse({
        'notifications': notif_list,
        'unread_count': unread_count
    })


@login_required(login_url="/")
def api_notifications_poll(request):
    """Generic notification polling endpoint for all users."""
    from ui.models import Notification
    from django.utils import timezone

    notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:5]
    unread_count = Notification.objects.filter(user=request.user, is_read=False).count()

    notif_list = []
    for n in notifications:
        delta = timezone.now() - n.created_at
        if delta.seconds < 60:
            time_ago = "Ahora"
        elif delta.seconds < 3600:
            time_ago = f"{delta.seconds // 60} min"
        elif delta.days == 0:
            time_ago = f"{delta.seconds // 3600} hora{'s' if delta.seconds // 3600 > 1 else ''}"
        else:
            time_ago = f"{delta.days} día{'s' if delta.days > 1 else ''}"

        notif_list.append({
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'type': n.notification_type,
            'icon': n.icon,
            'link': n.link,
            'is_read': n.is_read,
            'time_ago': time_ago
        })

    return JsonResponse({
        'notifications': notif_list,
        'unread_count': unread_count
    })


@login_required(login_url="/")
def api_notifications_list(request):
    """Full notification list endpoint for notifications page."""
    from ui.models import Notification
    from django.utils import timezone
    from datetime import timedelta

    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def format_time_ago(created_at):
        delta = now - created_at
        if delta.seconds < 60 and delta.days == 0:
            return "Ahora"
        elif delta.seconds < 3600 and delta.days == 0:
            return f"{delta.seconds // 60} min"
        elif delta.days == 0:
            return f"{delta.seconds // 3600} hora{'s' if delta.seconds // 3600 > 1 else ''}"
        elif delta.days == 1:
            return "Ayer"
        else:
            return f"{delta.days} dias"

    def serialize_notif(n):
        return {
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'notification_type': n.notification_type,
            'icon': n.icon or 'bell',
            'link': n.link or '',
            'is_read': n.is_read,
            'time_ago': format_time_ago(n.created_at),
            'created_at': n.created_at.isoformat()
        }

    # Unread notifications
    unread = list(Notification.objects.filter(
        user=request.user,
        is_read=False
    ).order_by('-created_at')[:50])

    # Today's read notifications
    today = list(Notification.objects.filter(
        user=request.user,
        is_read=True,
        created_at__gte=today_start
    ).order_by('-created_at')[:30])

    # Earlier read notifications
    earlier = list(Notification.objects.filter(
        user=request.user,
        is_read=True,
        created_at__lt=today_start
    ).order_by('-created_at')[:30])

    return JsonResponse({
        'unread': [serialize_notif(n) for n in unread],
        'today': [serialize_notif(n) for n in today],
        'earlier': [serialize_notif(n) for n in earlier]
    })


@staff_member_required
def admin_support(request):
    """Admin support center view — shows all tickets and manages FAQs."""
    from ui.models import SupportTicket, SupportFAQ

    from django.db.models import Case, When, IntegerField
    # Los tickets cerrados siempre quedan al final; el resto, los mas recientes arriba.
    tickets = SupportTicket.objects.select_related('created_by').annotate(
        _closed_order=Case(When(status='CLOSED', then=1), default=0, output_field=IntegerField())
    ).order_by('_closed_order', '-created_at')
    faqs = SupportFAQ.objects.filter(is_active=True)

    context = {
        'title': 'Centro de Soporte',
        'active_nav': 'support',
        'tickets': tickets,
        'faqs': faqs,
        'ticket_categories': SupportTicket._meta.get_field('category').choices,
        'ticket_statuses': SupportTicket._meta.get_field('status').choices,
    }
    return render(request, "admin/support/index.html", context)


@csrf_exempt
@require_http_methods(["POST"])
def api_forgot_password(request):
    """Solicitud de restablecimiento de contrasena desde el login (sin autenticar).
    Crea un ticket de soporte para el administrador con el usuario de acceso."""
    import json
    from ui.models import SupportTicket, SupportTicketPriority, SupportTicketCategory, SupportTicketStatus, Notification
    from django.contrib.auth import get_user_model
    User = get_user_model()

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'success': False, 'error': 'Solicitud invalida'}, status=400)

    login_name = (data.get('username') or '').strip()
    if not login_name:
        return JsonResponse({'success': False, 'error': 'Escribe tu usuario de acceso.'}, status=400)

    # Buscar al usuario por username o correo
    user = User.objects.filter(username__iexact=login_name).first()
    if user is None and '@' in login_name:
        user = User.objects.filter(email__iexact=login_name).first()

    generic_ok = {
        'success': True,
        'message': 'Solicitud enviada al administrador. Te contactaran para restablecer tu contrasena.'
    }

    # Por seguridad respondemos igual aunque el usuario no exista
    if user is None:
        return JsonResponse(generic_ok)

    full_name = user.get_full_name() or user.username
    try:
        ticket = SupportTicket.objects.create(
            subject=f'Restablecer contrasena - {user.username}',
            category=SupportTicketCategory.ACCOUNT,
            priority=SupportTicketPriority.HIGH,
            status=SupportTicketStatus.OPEN,
            description=(
                f'El usuario "{user.username}" ({full_name}) solicito restablecer su '
                f'contrasena desde la pantalla de inicio de sesion. '
                f'Correo registrado: {user.email or "no registrado"}.'
            ),
            created_by=user,
        )
        # Notificar a los administradores
        for admin_user in User.objects.filter(is_staff=True):
            Notification.objects.create(
                user=admin_user,
                title='Solicitud de contrasena',
                message=f'{full_name} solicito restablecer su contrasena (usuario: {user.username}).',
                notification_type='alert',
                icon='key',
                link='/admin/support/',
            )
    except Exception:
        return JsonResponse({'success': False, 'error': 'No se pudo enviar la solicitud. Intenta mas tarde.'}, status=500)

    return JsonResponse(generic_ok)


@login_required(login_url="/")
def api_support_ticket_create(request):
    """Generic API — any authenticated role can create a support ticket.
    Accepts both JSON and multipart/form-data (for file attachments).
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
    try:
        from ui.models import SupportTicket, SupportTicketPriority, SupportTicketCategory, Notification
        from django.contrib.auth import get_user_model
        User = get_user_model()

        content_type = request.content_type or ''
        if 'multipart' in content_type:
            subject = request.POST.get('subject', '').strip()
            category = request.POST.get('category', 'other').strip()
            priority = request.POST.get('priority', 'MEDIUM').strip().upper()
            description = request.POST.get('description', '').strip()
            attachment = request.FILES.get('attachment')
        else:
            import json
            data = json.loads(request.body)
            subject = data.get('subject', '').strip()
            category = data.get('category', 'other').strip()
            priority = data.get('priority', 'MEDIUM').strip().upper()
            description = data.get('description', '').strip()
            attachment = None

        if not subject:
            return JsonResponse({'success': False, 'error': 'Asunto requerido'}, status=400)
        if not description:
            return JsonResponse({'success': False, 'error': 'Descripción requerida'}, status=400)

        if priority not in [p.value for p in SupportTicketPriority]:
            priority = SupportTicketPriority.MEDIUM
        if category not in [c.value for c in SupportTicketCategory]:
            category = SupportTicketCategory.OTHER

        ticket = SupportTicket.objects.create(
            created_by=request.user,
            subject=subject,
            category=category,
            priority=priority,
            description=description,
            attachment=attachment,
        )

        sender_name = request.user.get_full_name() or request.user.username
        for admin_user in User.objects.filter(is_staff=True).exclude(pk=request.user.pk):
            Notification.objects.create(
                user=admin_user,
                title='Nuevo ticket de soporte',
                message=f'{sender_name} creó el ticket: {subject}',
                notification_type='alert',
                icon='circle-alert',
                link='/admin/support/',
            )

        return JsonResponse({'success': True, 'ticket_id': ticket.id, 'message': 'Ticket creado exitosamente'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@staff_member_required
def api_admin_support_ticket_update(request, ticket_id):
    """Admin updates ticket status and/or adds resolution notes."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
    try:
        import json
        from ui.models import SupportTicket, SupportTicketStatus
        from django.utils import timezone

        data = json.loads(request.body)
        ticket = SupportTicket.objects.get(pk=ticket_id)
        new_status = data.get('status', '').strip().upper()
        notes = data.get('resolution_notes', '').strip()

        if new_status and new_status in [s.value for s in SupportTicketStatus]:
            ticket.status = new_status
            if new_status in (SupportTicketStatus.RESOLVED, SupportTicketStatus.CLOSED):
                ticket.resolved_at = timezone.now()
                ticket.resolved_by = request.user
        if notes:
            ticket.resolution_notes = notes
        ticket.save()

        return JsonResponse({'success': True})
    except SupportTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@staff_member_required
def api_admin_faq_create(request):
    """Admin creates a FAQ entry."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
    try:
        import json
        from ui.models import SupportFAQ

        data = json.loads(request.body)
        question = data.get('question', '').strip()
        answer = data.get('answer', '').strip()
        category = data.get('category', '').strip()
        target_role = data.get('target_role', '').strip()

        if not question or not answer:
            return JsonResponse({'success': False, 'error': 'Pregunta y respuesta son requeridas'}, status=400)

        faq = SupportFAQ.objects.create(
            question=question,
            answer=answer,
            category=category,
            target_role=target_role,
            created_by=request.user,
        )
        role_labels = {'NURSE': 'Enfermera', 'DOCTOR': 'Doctor', 'TECHNICIAN': 'Tecnólogo', 'RECEPTION': 'Recepción', '': 'Todos'}
        return JsonResponse({'success': True, 'id': faq.id, 'question': faq.question, 'answer': faq.answer, 'category': faq.category, 'target_role': faq.target_role, 'role_label': role_labels.get(faq.target_role, faq.target_role)})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@staff_member_required
def api_admin_faq_delete(request, faq_id):
    """Admin deletes a FAQ entry."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
    try:
        from ui.models import SupportFAQ
        SupportFAQ.objects.filter(pk=faq_id).delete()
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url="/")
def api_support_faqs(request):
    """Returns all active FAQs for any authenticated role."""
    from ui.models import SupportFAQ
    faqs = list(SupportFAQ.objects.filter(is_active=True).values('id', 'question', 'answer', 'category'))
    return JsonResponse({'faqs': faqs})


@login_required(login_url="/")
def api_support_ticket_messages(request, ticket_id):
    """GET: list messages. POST: send a message. Only ticket owner or admin can access."""
    from ui.models import SupportTicket, SupportTicketMessage, SupportTicketStatus, Notification
    from django.contrib.auth import get_user_model
    User = get_user_model()

    try:
        ticket = SupportTicket.objects.select_related('created_by').get(pk=ticket_id)
    except SupportTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    is_admin = request.user.is_staff or request.user.is_superuser
    is_owner = ticket.created_by == request.user
    if not is_admin and not is_owner:
        return JsonResponse({'success': False, 'error': 'Sin acceso'}, status=403)

    if request.method == 'GET':
        msgs = ticket.messages.select_related('sender').all()
        data = [{
            'id': m.id,
            'sender_name': m.sender.get_full_name() or m.sender.username if m.sender else 'Sistema',
            'sender_is_admin': m.sender.is_staff if m.sender else False,
            'content': m.content,
            'created_at': m.created_at.strftime('%d/%m/%Y %H:%M'),
            'is_mine': m.sender == request.user,
        } for m in msgs]
        return JsonResponse({
            'messages': data,
            'ticket_status': ticket.status,
            'ticket_subject': ticket.subject,
            'is_closed': ticket.status == SupportTicketStatus.CLOSED,
        })

    if request.method == 'POST':
        if ticket.status == SupportTicketStatus.CLOSED:
            return JsonResponse({'success': False, 'error': 'El ticket está cerrado'}, status=400)
        import json
        try:
            data = json.loads(request.body)
        except Exception:
            return JsonResponse({'success': False, 'error': 'JSON inválido'}, status=400)

        content = data.get('content', '').strip()
        close_ticket = data.get('close', False)
        if not content and not close_ticket:
            return JsonResponse({'success': False, 'error': 'Mensaje vacío'}, status=400)

        msg = None
        if content:
            msg = SupportTicketMessage.objects.create(
                ticket=ticket,
                sender=request.user,
                content=content,
            )
            # Notify the other party
            sender_name = request.user.get_full_name() or request.user.username
            if is_admin:
                Notification.objects.create(
                    user=ticket.created_by,
                    title=f'Respuesta a tu ticket: {ticket.subject}',
                    message=sender_name + ': ' + content[:80],
                    notification_type='message',
                    icon='bell',
                    link='',
                )
            else:
                for admin_user in User.objects.filter(is_staff=True).exclude(pk=request.user.pk):
                    Notification.objects.create(
                        user=admin_user,
                        title=f'Respuesta en ticket T-{ticket.id}',
                        message=sender_name + ': ' + content[:80],
                        notification_type='message',
                        icon='bell',
                        link='/admin/support/',
                    )

        if close_ticket and is_admin:
            from django.utils import timezone
            ticket.status = SupportTicketStatus.CLOSED
            ticket.resolved_at = timezone.now()
            ticket.resolved_by = request.user
            ticket.save()

        return JsonResponse({
            'success': True,
            'message': {
                'id': msg.id if msg else None,
                'sender_name': request.user.get_full_name() or request.user.username,
                'sender_is_admin': request.user.is_staff,
                'content': content,
                'created_at': msg.created_at.strftime('%d/%m/%Y %H:%M') if msg else '',
                'is_mine': True,
            } if msg else None,
            'closed': close_ticket and is_admin,
        })

    return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)


# ============ NURSE PORTAL VIEWS ============

def nurse_login(request):
    """Redirige al login principal."""
    return redirect("/")


def nurse_logout(request):
    """Nurse logout - redirige al login principal."""
    logout(request)
    return redirect("/")


def get_nurse_context(request):
    """Helper to get nurse/employee data for templates."""
    from staff.models import MedicalStaff
    from ui.models import GeneralSettings
    from users.models import UserRole

    context = {
        'hospital_settings': GeneralSettings.load(),
        'nurse': None,
        'is_reception': False,
        'is_nurse': False,
        'is_head_nurse': False,
        'is_supervisor': False,
    }

    if request.user.is_authenticated:
        # Determinar tipo de enfermera
        context['is_reception'] = request.user.has_role(UserRole.RECEPTION)
        context['is_nurse'] = request.user.has_role(UserRole.NURSE)
        context['is_head_nurse'] = request.user.has_role(UserRole.HEAD_NURSE)

        # Buscar el registro de MedicalStaff asociado al usuario
        try:
            nurse = MedicalStaff.objects.select_related(
                'job_position', 'job_position__department'
            ).get(user=request.user)
            context['nurse'] = nurse
            # Verificar si es supervisor (por cargo o por rol)
            if nurse.job_position and nurse.job_position.is_supervisor:
                context['is_supervisor'] = True
            if context['is_head_nurse']:
                context['is_supervisor'] = True
        except MedicalStaff.DoesNotExist:
            pass

    return context


@nurse_required
def nurse_dashboard(request):
    """Nurse main dashboard."""
    from django.utils import timezone
    from datetime import timedelta
    from appointments.models import Appointment
    from patients.models import Patient

    context = get_nurse_context(request)
    today = timezone.now().date()
    now = timezone.now()

    # Stats for reception dashboard
    if context.get('is_reception'):
        # Waiting patients (patients registered today, simulating a waiting room)
        waiting_patients_qs = Patient.objects.filter(
            is_active=True,
            created_at__date=today  # Only today's registrations
        ).order_by('-created_at')[:10]

        waiting_patients = []
        for i, patient in enumerate(waiting_patients_qs[:5], start=1):
            # Calculate wait time - limit to reasonable values (max 24 hours)
            if patient.created_at:
                wait_delta = now - patient.created_at
                wait_minutes = int(wait_delta.total_seconds() // 60)
                # Cap at 24 hours (1440 minutes) and show 0 if negative
                wait_minutes = max(0, min(wait_minutes, 1440))
            else:
                wait_minutes = 0
            waiting_patients.append({
                'first_name': patient.first_name,
                'last_name': patient.last_name,
                'ticket': f"{i:03d}",
                'wait_minutes': wait_minutes,
            })

        # Today's appointments
        appointments_today = Appointment.objects.filter(
            start_at__date=today
        ).select_related('patient', 'doctor__user').order_by('start_at')[:10]

        # Upcoming appointments
        upcoming_appointments = Appointment.objects.filter(
            start_at__date__gt=today
        ).select_related('patient', 'doctor__user').order_by('start_at')[:5]

        # Stats
        today_appointments_count = Appointment.objects.filter(start_at__date=today).count()
        completed_today = Appointment.objects.filter(
            start_at__date=today,
            status__in=['ATTENDED', 'COMPLETED']
        ).count()

        # Registered today
        registered_today = Patient.objects.filter(
            created_at__date=today
        ).count()

        # Recent activities - patient registrations + completed appointments
        raw_events = []

        for patient in Patient.objects.filter(created_at__gte=now - timedelta(hours=24)).order_by('-created_at')[:5]:
            raw_events.append(('register', patient.created_at, f'Paciente <strong>{patient.first_name} {patient.last_name}</strong> registrado'))

        for apt in Appointment.objects.filter(
            start_at__date=today, status__in=['ATTENDED', 'COMPLETED']
        ).select_related('patient').order_by('-start_at')[:5]:
            raw_events.append(('appointment', apt.start_at, f'Cita de <strong>{apt.patient.first_name} {apt.patient.last_name}</strong> completada'))

        raw_events.sort(key=lambda x: x[1], reverse=True)

        recent_activities = []
        for ev_type, ev_time, ev_desc in raw_events[:8]:
            time_diff = now - ev_time
            total_secs = int(time_diff.total_seconds())
            if total_secs < 60:
                time_ago = "Hace unos segundos"
            elif total_secs < 3600:
                time_ago = f"Hace {total_secs // 60} minutos"
            elif total_secs < 86400:
                time_ago = f"Hace {total_secs // 3600} horas"
            else:
                time_ago = ev_time.strftime('%d/%m %H:%M')
            recent_activities.append({'type': ev_type, 'description': ev_desc, 'time_ago': time_ago})

        # Get actual bed statistics from Room model
        from rooms.models import Room, RoomType, RoomStatus, RoomAllotment

        all_rooms = Room.objects.filter(is_active=True)
        total_capacity = sum(r.capacity for r in all_rooms)
        total_occupied = sum(r.occupied_beds for r in all_rooms)
        icu_rooms = all_rooms.filter(room_type=RoomType.ICU)
        icu_occupied = sum(r.occupied_beds for r in icu_rooms)
        beds_available = total_capacity - total_occupied

        # Build beds list for template display
        beds_list = []
        for room in all_rooms[:12]:  # Limit to 12 for display
            beds_list.append({
                'number': room.room_number,
                'status': 'available' if room.is_available else ('critical' if room.room_type == RoomType.ICU else 'occupied')
            })

        context.update({
            'waiting_count': len(waiting_patients),
            'waiting_patients': waiting_patients,
            'today_appointments': today_appointments_count,
            'remaining_appointments': today_appointments_count - completed_today,
            'available_beds': beds_available,
            'registered_today': registered_today,
            'appointments_today': appointments_today,
            'upcoming_appointments': upcoming_appointments,
            'recent_activities': recent_activities[:3],
            'all_activities': recent_activities,
            'beds': beds_list,
            'beds_available': beds_available,
            'beds_occupied': total_occupied,
            'beds_icu': icu_occupied,
            'beds_total': total_capacity,
            'stats_registered': registered_today,
            'stats_appointments': completed_today,
            'stats_admissions': RoomAllotment.objects.filter(allotment_date__date=today, status='ACTIVE').count(),
        })
    else:
        # Clinical nurse dashboard - datos reales de la enfermera
        from patients.models import (NursePatientAssignment, NurseTask, NursingNote,
                                     HospitalOrder, HospitalOrderType, HospitalOrderStatus)

        # Pacientes asignados a esta enfermera
        assigned_ids = list(NursePatientAssignment.objects.filter(
            nurse=request.user, is_active=True
        ).values_list('patient_id', flat=True))
        assigned_patients = list(Patient.objects.filter(
            id__in=assigned_ids, is_active=True
        ).order_by('first_name', 'last_name')[:3])

        active_alerts_count = Patient.objects.filter(
            id__in=assigned_ids, medical_status__in=['CRITICAL', 'SERIOUS', 'ICU']
        ).count()
        critical_alerts_count = Patient.objects.filter(
            id__in=assigned_ids, medical_status__in=['CRITICAL', 'ICU']
        ).count()

        # Tareas pendientes de la enfermera
        prio_disp = {'high': 'Alta', 'medium': 'Media', 'low': 'Baja'}
        pending_tasks = []
        for t in NurseTask.objects.filter(assigned_to=request.user).exclude(
            status='completed'
        ).select_related('patient').order_by('-created_at')[:3]:
            pending_tasks.append({
                'title': t.title,
                'priority': t.priority or 'medium',
                'priority_display': prio_disp.get(t.priority, 'Media'),
                'due_time': t.due_date.strftime('%d/%m') if t.due_date else 'Hoy',
            })

        # Planes de cuidado pendientes de los pacientes asignados (tambien son
        # tareas pendientes para la enfermera de turno).
        if assigned_ids and len(pending_tasks) < 3:
            from patients.models import CarePlan
            for cp in CarePlan.objects.filter(
                patient_id__in=assigned_ids, is_completed=False
            ).select_related('patient').order_by('-created_at')[:3]:
                pending_tasks.append({
                    'title': f"{cp.title} - {cp.patient.first_name} {cp.patient.last_name}",
                    'priority': cp.priority or 'medium',
                    'priority_display': prio_disp.get(cp.priority, 'Media'),
                    'due_time': cp.scheduled_time.strftime('%H:%M') if cp.scheduled_time else 'Hoy',
                })
            pending_tasks = pending_tasks[:3]

        # Medicamentos del turno (ordenes activas de pacientes asignados)
        shift_medications = []
        if assigned_ids:
            for o in HospitalOrder.objects.filter(
                patient_id__in=assigned_ids,
                order_type=HospitalOrderType.MEDICATION,
                status__in=[HospitalOrderStatus.PENDING, HospitalOrderStatus.IN_PROGRESS]
            ).select_related('patient').order_by('-created_at')[:3]:
                shift_medications.append({
                    'medication_name': o.medication_name,
                    'patient_name': f"{o.patient.first_name} {o.patient.last_name}",
                    'scheduled_time': o.medication_frequency or 'Programado',
                    'status': 'pending',
                    'status_display': o.get_status_display(),
                })

        # Notas recientes de pacientes asignados
        recent_notes = []
        if assigned_ids:
            for n in NursingNote.objects.filter(
                patient_id__in=assigned_ids
            ).select_related('nurse', 'patient').order_by('-created_at')[:3]:
                author = (n.nurse.get_full_name() or n.nurse.username) if n.nurse else 'Enfermeria'
                initials = ''.join([w[0].upper() for w in author.split()[:2]]) if author else '?'
                recent_notes.append({
                    'initials': initials,
                    'author_name': author,
                    'created_at': n.created_at,
                    'content': n.content,
                })

        context.update({
            'assigned_patients_count': len(assigned_ids),
            'active_alerts_count': active_alerts_count,
            'critical_alerts_count': critical_alerts_count,
            'medications_count': len(shift_medications),
            'pending_medications_count': len(shift_medications),
            'shift_tasks_count': len(pending_tasks),
            'assigned_patients': assigned_patients,
            'pending_tasks': pending_tasks,
            'shift_medications': shift_medications,
            'recent_notes': recent_notes,
        })

    context.update({
        'title': 'Dashboard',
        'active_nav': 'dashboard',
    })
    return render(request, "nurse/dashboard.html", context)


@nurse_required
def nurse_calendar(request):
    """Nurse calendar/schedule view - shows all hospital appointments."""
    from datetime import datetime, timedelta
    from django.utils import timezone

    now = timezone.now()
    today = now.date()

    # Get all appointments for the calendar (past 30 days to future 60 days)
    start_date = today - timedelta(days=30)
    end_date = today + timedelta(days=60)

    appointments = Appointment.objects.filter(
        start_at__date__gte=start_date,
        start_at__date__lte=end_date
    ).select_related('patient', 'doctor__user').order_by('start_at')

    # Format appointments for calendar
    calendar_events = []
    for apt in appointments:
        calendar_events.append({
            'id': apt.id,
            'title': f"{apt.patient.first_name} {apt.patient.last_name}",
            'start': apt.start_at.isoformat(),
            'end': apt.end_at.isoformat() if apt.end_at else (apt.start_at + timedelta(minutes=30)).isoformat(),
            'doctor': f"Dr. {apt.doctor.user.first_name} {apt.doctor.user.last_name}" if apt.doctor else "",
            'status': apt.status,
            'reason': apt.reason or "Consulta",
        })

    context = get_nurse_context(request)
    context.update({
        'title': 'Calendario',
        'active_nav': 'calendar',
        'appointments': appointments,
        'calendar_events': calendar_events,
    })
    return render(request, "nurse/calendar.html", context)


@nurse_required
def nurse_patients(request):
    """Nurse patients list view - filtered by role."""
    from patients.models import Patient, NursePatientAssignment
    from rooms.models import RoomAllotment
    from emergencies.models import EmergencyVisit

    context = get_nurse_context(request)
    nurse = context.get('nurse')

    title = 'Mis Pacientes'
    patients = Patient.objects.none()

    if context.get('is_reception'):
        # Recepcionista: ve pacientes que han pasado por emergencias en su departamento
        if nurse and nurse.job_position and nurse.job_position.department:
            department = nurse.job_position.department
            # Pacientes que han tenido visitas de emergencia en este departamento
            patient_ids = EmergencyVisit.objects.filter(
                department=department
            ).values_list('patient_id', flat=True).distinct()
            patients = Patient.objects.filter(
                id__in=patient_ids
            ).order_by('first_name', 'last_name')
            title = f'Pacientes - {department.name}'
        else:
            # Sin departamento, mostrar todos los pacientes activos
            patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')
            title = 'Todos los Pacientes'
    elif context.get('is_supervisor') or context.get('is_head_nurse'):
        # Enfermera Jefe: ve TODOS los pacientes hospitalizados de su mismo
        # departamento y mismo piso.
        from rooms.models import AllotmentStatus
        jp = nurse.job_position if nurse else None
        dept_ids = set()
        nurse_floor = None
        dept_name = ''
        if jp:
            if jp.department_id:
                dept_ids.add(jp.department_id)
                dept_name = jp.department.name if jp.department_id else ''
            if jp.unit_id and jp.unit and jp.unit.department_id:
                dept_ids.add(jp.unit.department_id)
            nurse_floor = jp.floor

        allots = RoomAllotment.objects.filter(
            status=AllotmentStatus.ACTIVE
        ).select_related('room')
        if dept_ids:
            allots = allots.filter(department_id__in=dept_ids)
        else:
            allots = allots.none()
        if nurse_floor is not None:
            allots = allots.filter(room__floor=nurse_floor)

        patient_ids = list(allots.values_list('patient_id', flat=True))
        patients = Patient.objects.filter(
            id__in=patient_ids, is_active=True
        ).order_by('first_name', 'last_name')
        title = f'Pacientes - {dept_name}' if dept_name else 'Pacientes de mi piso'
        if nurse_floor is not None:
            title += f' (Piso {nurse_floor})'
    else:
        # Enfermera clínica: pacientes asignados a ella + pacientes en puestos URPA
        from departments.models import UnitPost
        from staff.models import MedicalStaff

        assigned_patient_ids = set(NursePatientAssignment.objects.filter(
            nurse=request.user,
            is_active=True
        ).values_list('patient_id', flat=True))

        # También incluir pacientes en puestos donde la enfermera está asignada
        try:
            nurse_staff = MedicalStaff.objects.get(user=request.user)
            post_patient_ids = set(UnitPost.objects.filter(
                assigned_nurse=nurse_staff,
                current_patient__isnull=False
            ).values_list('current_patient_id', flat=True))
            assigned_patient_ids = assigned_patient_ids.union(post_patient_ids)
        except MedicalStaff.DoesNotExist:
            pass

        patients = Patient.objects.filter(
            id__in=assigned_patient_ids,
            is_active=True
        ).order_by('first_name', 'last_name')

    context.update({
        'title': title,
        'active_nav': 'patients',
        'patients': patients,
        'total_assigned': patients.count(),
    })
    return render(request, "nurse/patients.html", context)


@nurse_required
def nurse_patient_detail(request, patient_id):
    """Nurse patient detail view - clinical information only."""
    from patients.models import Patient, NursePatientAssignment, CarePlan
    from django.db.models import Case, When, IntegerField
    from emergencies.models import EmergencyVisit

    # Get nurse context (includes is_reception, is_head_nurse, etc.)
    context = get_nurse_context(request)

    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        from django.http import Http404
        raise Http404("Paciente no encontrado")

    # Check if current nurse is assigned to this patient
    is_assigned = NursePatientAssignment.objects.filter(
        nurse=request.user,
        patient=patient,
        is_active=True
    ).exists()

    # Get care plans ordered by priority
    care_plan_order = Case(
        When(priority='high', then=1),
        When(priority='medium', then=2),
        When(priority='low', then=3),
        default=2,
        output_field=IntegerField()
    )
    care_plans = CarePlan.objects.filter(patient=patient).annotate(
        priority_order=care_plan_order
    ).order_by('is_completed', 'priority_order', 'scheduled_time')

    # Get emergency visits for this patient (useful for reception)
    emergency_visits = EmergencyVisit.objects.filter(
        patient=patient
    ).select_related('department', 'triage').order_by('-arrival_at')[:10]

    # Get appointments for this patient
    from appointments.models import Appointment
    appointments = Appointment.objects.filter(
        patient=patient
    ).select_related('doctor__user').order_by('-start_at')[:10]

    # Get surgeries for this patient (including postoperative info)
    from surgery.models import Surgery, SurgeryStatus
    surgeries = Surgery.objects.filter(
        patient=patient
    ).select_related('surgeon__user', 'anesthesiologist__user', 'operating_room').order_by('-scheduled_date', '-actual_start')[:10]

    # Get vital signs for this patient (all sources: URPA, consulta, manual, IoT)
    from records.models import VitalSigns
    _hs_pd = _hospitalization_start(patient)
    vitals_history = VitalSigns.objects.filter(patient=patient).select_related('recorded_by')
    if _hs_pd:
        vitals_history = vitals_history.filter(recorded_at__gte=_hs_pd)
    vitals_history = vitals_history.order_by('-recorded_at')[:30]
    latest_vital = vitals_history.first()

    # Get prescriptions and their medications
    from ui.models import Prescription, PrescriptionMedication
    prescriptions = Prescription.objects.filter(
        patient=patient
    ).prefetch_related('medications').select_related('doctor__user').order_by('-date')[:20]

    # Get nursing notes
    from patients.models import NursingNote
    nursing_notes = NursingNote.objects.filter(patient=patient).select_related('nurse')
    if _hs_pd:
        nursing_notes = nursing_notes.filter(created_at__gte=_hs_pd)
    nursing_notes = nursing_notes.order_by('-created_at')[:20]

    # Get lab orders with results
    from ui.models import LabOrder
    lab_orders = LabOrder.objects.filter(
        patient=patient
    ).prefetch_related('items__exam').order_by('-ordered_at')[:20]

    context.update({
        'title': f'{patient.first_name} {patient.last_name}',
        'active_nav': 'patients',
        'patient': patient,
        'is_assigned': is_assigned,
        'care_plans': care_plans,
        'emergency_visits': emergency_visits,
        'appointments': appointments,
        'surgeries': surgeries,
        'vitals_history': vitals_history,
        'latest_vital': latest_vital,
        'prescriptions': prescriptions,
        'nursing_notes': nursing_notes,
        'lab_orders': lab_orders,
    })
    return render(request, "nurse/patient_detail.html", context)


def _hospitalization_start(patient):
    """Fecha/hora de inicio de la hospitalizacion ACTIVA del paciente.
    Sirve para que los registros (medicamentos, signos, notas, tareas) muestren
    solo lo de la estadia actual y no los de hospitalizaciones anteriores.
    Devuelve None si el paciente no esta hospitalizado actualmente."""
    try:
        from rooms.models import RoomAllotment, AllotmentStatus
        a = RoomAllotment.objects.filter(
            patient=patient, status=AllotmentStatus.ACTIVE
        ).order_by('-allotment_date').first()
        return a.allotment_date if a else None
    except Exception:
        return None


@nurse_required
def nurse_vitals(request):
    """Nurse vital signs - patient list view (solo pacientes asignados)."""
    from django.db.models import Subquery, OuterRef
    from patients.models import NursePatientAssignment
    from records.models import IoTDevice, VitalSigns
    from departments.models import UnitPost
    from staff.models import MedicalStaff

    # Get IDs of patients assigned to this nurse via NursePatientAssignment
    assigned_patient_ids = set(
        NursePatientAssignment.objects.filter(
            nurse=request.user,
            is_active=True
        ).values_list('patient_id', flat=True)
    )

    # También incluir pacientes en puestos (URPA, etc.) donde la enfermera está asignada
    try:
        nurse_staff = MedicalStaff.objects.get(user=request.user)
        post_patient_ids = set(UnitPost.objects.filter(
            assigned_nurse=nurse_staff,
            current_patient__isnull=False
        ).values_list('current_patient_id', flat=True))
        assigned_patient_ids = assigned_patient_ids.union(post_patient_ids)
    except MedicalStaff.DoesNotExist:
        pass

    # Get only assigned patients
    patients = list(Patient.objects.filter(
        id__in=assigned_patient_ids,
        is_active=True
    ).order_by("last_name", "first_name"))

    # Ultimo signo vital de cada paciente, SOLO de su hospitalizacion actual
    # (asi no se muestran datos de hospitalizaciones anteriores).
    for p in patients:
        _hs = _hospitalization_start(p)
        lv_qs = VitalSigns.objects.filter(patient=p)
        if _hs:
            lv_qs = lv_qs.filter(recorded_at__gte=_hs)
        lv = lv_qs.order_by("-recorded_at").first()
        p.last_vital_id = lv.id if lv else None
        p.last_vital_date = lv.recorded_at if lv else None
        p.last_vital_status = lv.status if lv else None
        p.last_heart_rate = lv.heart_rate if lv else None
        p.last_spo2 = lv.spo2 if lv else None
        p.last_systolic = lv.systolic_pressure if lv else None
        p.last_diastolic = lv.diastolic_pressure if lv else None
        p.last_temperature = lv.temperature if lv else None
        p.last_data_source = lv.data_source if lv else None

    # Get online IoT devices
    iot_devices = IoTDevice.objects.filter(is_active=True).select_related("assigned_patient")
    online_devices = iot_devices.filter(status="ONLINE")

    # Get patients with IoT devices assigned
    patients_with_iot = set(iot_devices.filter(assigned_patient__isnull=False).values_list("assigned_patient_id", flat=True))

    context = get_nurse_context(request)
    context.update({
        'title': 'Signos Vitales',
        'active_nav': 'vitals',
        'patients': patients,
        'patients_with_iot': patients_with_iot,
        'iot_devices': iot_devices,
        'online_devices_count': online_devices.count(),
        'total_patients': len(patients),
    })
    return render(request, "nurse/vitals.html", context)


@nurse_required
def nurse_vitals_detail(request, patient_id):
    """Nurse vital signs detail view for a specific patient."""
    from records.models import IoTDevice, VitalSigns
    from django.contrib import messages

    try:
        patient = Patient.objects.get(pk=patient_id, is_active=True)
    except Patient.DoesNotExist:
        from django.http import Http404
        raise Http404("Paciente no encontrado")

    # Handle POST request to connect/disconnect IoT device
    if request.method == 'POST':
        from records.models import MonitoringSession
        action = request.POST.get('action')
        device_id = request.POST.get('device_id')

        if action == 'connect' and device_id:
            try:
                device = IoTDevice.objects.get(id=device_id, is_active=True)
                device.assigned_patient = patient
                device.save()
                # Crear nueva sesion de monitoreo
                MonitoringSession.objects.create(patient=patient, device=device)
                messages.success(request, f'Paciente conectado a {device.name} - Nueva sesion de monitoreo iniciada')
            except IoTDevice.DoesNotExist:
                messages.error(request, 'Dispositivo no encontrado')

        elif action == 'disconnect' and device_id:
            try:
                device = IoTDevice.objects.get(id=device_id)
                # Cerrar sesiones activas de este dispositivo con este paciente
                active_sessions = MonitoringSession.objects.filter(
                    patient=patient, device=device, is_active=True
                )
                for session in active_sessions:
                    session.end_session()
                device.assigned_patient = None
                device.save()
                messages.success(request, f'Paciente desconectado de {device.name} - Sesion de monitoreo finalizada')
            except IoTDevice.DoesNotExist:
                pass

        return redirect('nurse-vitals-detail', patient_id=patient_id)

    # Get all vital signs for this patient
    vitals = VitalSigns.objects.filter(patient=patient).select_related("recorded_by", "iot_device", "monitoring_session")
    _hs = _hospitalization_start(patient)
    if _hs:
        vitals = vitals.filter(recorded_at__gte=_hs)
    vitals = vitals.order_by("-recorded_at")

    # Get IoT devices currently connected to this patient
    connected_devices = IoTDevice.objects.filter(assigned_patient=patient, is_active=True)

    # Get available IoT devices (not assigned to anyone)
    available_devices = IoTDevice.objects.filter(assigned_patient__isnull=True, is_active=True)

    # Get latest vital signs
    latest_vital = vitals.first()

    # Check if patient has any connected IoT device
    is_monitoring = connected_devices.exists()

    # Get monitoring sessions for this patient
    from records.models import MonitoringSession
    monitoring_sessions = MonitoringSession.objects.filter(patient=patient).prefetch_related('vital_signs').order_by('-started_at')[:10]

    context = get_nurse_context(request)
    context.update({
        'title': f'Signos Vitales - {patient.first_name} {patient.last_name}',
        'page_title': 'Signos Vitales',
        'active_nav': 'vitals',
        'patient': patient,
        'vitals': vitals[:50],
        'latest_vital': latest_vital,
        'connected_devices': connected_devices,
        'available_devices': available_devices,
        'is_monitoring': is_monitoring,
        'monitoring_sessions': monitoring_sessions,
    })
    return render(request, "nurse/vitals_detail.html", context)


@nurse_required
def nurse_medications(request):
    """Nurse medication administration view - only assigned patients."""
    from patients.models import NursePatientAssignment
    from departments.models import UnitPost
    from staff.models import MedicalStaff

    context = get_nurse_context(request)

    # Pacientes asignados via NursePatientAssignment
    assigned_patient_ids = set(NursePatientAssignment.objects.filter(
        nurse=request.user,
        is_active=True
    ).values_list('patient_id', flat=True))

    # También incluir pacientes en puestos (URPA, etc.) donde la enfermera está asignada
    try:
        nurse_staff = MedicalStaff.objects.get(user=request.user)
        post_patient_ids = set(UnitPost.objects.filter(
            assigned_nurse=nurse_staff,
            current_patient__isnull=False
        ).values_list('current_patient_id', flat=True))
        assigned_patient_ids = assigned_patient_ids.union(post_patient_ids)
    except MedicalStaff.DoesNotExist:
        pass

    patients = Patient.objects.filter(
        id__in=assigned_patient_ids,
        is_active=True
    ).order_by("last_name", "first_name")

    # Anotar cada paciente con conteo de medicamentos y habitación activa
    from ui.models import Prescription
    from rooms.models import RoomAllotment
    patients_list = list(patients)
    for patient in patients_list:
        active_allotment = RoomAllotment.objects.filter(patient=patient, status='ACTIVE').select_related('room').first()
        if active_allotment:
            patient.nurse_room = f"Hab. {active_allotment.room.room_number}" if active_allotment.room else "-"
            rx_list = Prescription.objects.filter(patient=patient, room_allotment=active_allotment, is_active=True).prefetch_related('medications')
        else:
            patient.nurse_room = "-"
            rx_list = Prescription.objects.filter(patient=patient, is_active=True).prefetch_related('medications')
        patient.nurse_med_count = sum(rx.medications.count() for rx in rx_list)

    context.update({
        'title': 'Medicamentos',
        'active_nav': 'medications',
        'patients': patients_list,
    })
    return render(request, "nurse/medications.html", context)


@nurse_required
def nurse_medications_detail(request, patient_id):
    """Nurse medication detail view for a specific patient."""
    from ui.models import Prescription, PrescriptionMedication
    from patients.models import HospitalOrder, HospitalOrderType, HospitalOrderStatus, MedicationAdministration

    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        from django.http import Http404
        raise Http404("Paciente no encontrado")

    context = get_nurse_context(request)

    # Inicio de la hospitalizacion actual: solo se muestran registros de esta estadia
    hosp_start = _hospitalization_start(patient)

    # Obtener prescripciones activas del paciente (from outpatient visits)
    prescriptions = Prescription.objects.filter(
        patient=patient,
        is_active=True
    ).prefetch_related('medications').select_related('doctor')
    if hosp_start:
        prescriptions = prescriptions.filter(created_at__gte=hosp_start)

    # Obtener todos los medicamentos de las prescripciones activas
    medications = []
    for prescription in prescriptions:
        for med in prescription.medications.all():
            medications.append({
                'id': med.id,
                'type': 'prescription',
                'name': med.name,
                'dosage': med.dosage,
                'route': med.get_route_display(),
                'frequency': med.get_frequency_display(),
                'prescription': prescription,
                'doctor': prescription.doctor,
                'doctor_name': f"Dr. {prescription.doctor.user.first_name} {prescription.doctor.user.last_name}" if prescription.doctor and prescription.doctor.user else "N/A",
                'status': 'pending',
                'order_number': prescription.prescription_number,
            })

    # Obtener ordenes de medicamentos hospitalarios (de esta hospitalizacion)
    hospital_med_orders = HospitalOrder.objects.filter(
        patient=patient,
        order_type=HospitalOrderType.MEDICATION,
        status__in=[HospitalOrderStatus.PENDING, HospitalOrderStatus.IN_PROGRESS]
    ).select_related('doctor', 'doctor__user')
    if hosp_start:
        hospital_med_orders = hospital_med_orders.filter(created_at__gte=hosp_start)

    for order in hospital_med_orders:
        doctor_name = "N/A"
        if order.doctor and order.doctor.user:
            doctor_name = f"Dr. {order.doctor.user.first_name} {order.doctor.user.last_name}"
        medications.append({
            'id': order.id,
            'type': 'hospital_order',
            'name': order.medication_name,
            'dosage': order.medication_dosage,
            'route': order.medication_route,
            'frequency': order.medication_frequency,
            'duration': order.medication_duration,
            'hospital_order': order,
            'doctor_name': doctor_name,
            'status': order.status,
            'status_display': order.get_status_display(),
            'priority': order.priority,
            'priority_display': order.get_priority_display(),
            'order_number': order.order_number,
            'notes': order.notes,
            'created_at': order.created_at,
        })

    # Get recent administrations (de esta hospitalizacion)
    recent_administrations = MedicationAdministration.objects.filter(
        hospital_order__patient=patient
    ).select_related('nurse', 'hospital_order')
    if hosp_start:
        recent_administrations = recent_administrations.filter(administered_at__gte=hosp_start)
    recent_administrations = recent_administrations.order_by('-administered_at')[:20]

    context.update({
        'title': f'Medicamentos - {patient.first_name} {patient.last_name}',
        'active_nav': 'medications',
        'patient': patient,
        'medications': medications,
        'administrations': recent_administrations,
    })
    return render(request, "nurse/medications_detail.html", context)


@nurse_required
@require_http_methods(["POST"])
def api_nurse_administer_medication(request):
    """API for nurses to record medication administration."""
    import json
    from django.utils import timezone
    from patients.models import HospitalOrder, HospitalOrderType, HospitalOrderStatus, MedicationAdministration

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Datos invalidos'}, status=400)

    order_id = data.get('order_id')
    status = data.get('status', 'given')  # given, refused, held, not_available
    notes = data.get('notes', '')
    actual_dosage = data.get('actual_dosage', '')

    if not order_id:
        return JsonResponse({'success': False, 'error': 'Orden no especificada'}, status=400)

    try:
        order = HospitalOrder.objects.get(
            id=order_id,
            order_type=HospitalOrderType.MEDICATION
        )
    except HospitalOrder.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Orden no encontrada'}, status=404)

    # Create administration record
    administration = MedicationAdministration.objects.create(
        hospital_order=order,
        nurse=request.user,
        status=status,
        administered_at=timezone.now(),
        actual_dosage=actual_dosage or order.medication_dosage,
        notes=notes,
    )

    # Update order status if needed
    if status == 'given':
        order.status = HospitalOrderStatus.IN_PROGRESS
        order.save()

    return JsonResponse({
        'success': True,
        'administration_id': administration.id,
        'message': 'Administracion registrada correctamente'
    })


@nurse_required
def nurse_tasks(request):
    """Nurse tasks management view."""
    from patients.models import NurseTask, NursePatientAssignment
    from django.db.models import Case, When, IntegerField
    from users.models import User, UserRole
    from staff.models import MedicalStaff

    context = get_nurse_context(request)
    nurse = context.get('nurse')
    is_head_nurse = context.get('is_head_nurse', False)

    # Get tasks assigned to current user
    tasks = NurseTask.objects.filter(
        assigned_to=request.user
    ).select_related('patient', 'created_by').order_by(
        Case(
            When(status='in_progress', then=0),
            When(status='todo', then=1),
            When(status='completed', then=2),
            default=1,
            output_field=IntegerField()
        ),
        Case(
            When(priority='high', then=0),
            When(priority='medium', then=1),
            When(priority='low', then=2),
            default=1,
            output_field=IntegerField()
        ),
        '-created_at'
    )

    # Solo tareas de la hospitalizacion actual: las ligadas a un paciente deben
    # ser de su estadia activa; las tareas generales (sin paciente) se mantienen.
    from rooms.models import RoomAllotment, AllotmentStatus
    from django.db.models import Q as _QTasks
    _tpids = set(tasks.exclude(patient__isnull=True).values_list('patient_id', flat=True))
    if _tpids:
        _tstarts = {a.patient_id: a.allotment_date for a in RoomAllotment.objects.filter(
            patient_id__in=_tpids, status=AllotmentStatus.ACTIVE)}
        _tq = _QTasks(patient__isnull=True)
        for _pid, _s in _tstarts.items():
            _tq |= _QTasks(patient_id=_pid, created_at__gte=_s)
        tasks = tasks.filter(_tq)

    # Agregar flag can_delete a cada tarea
    # Solo puede eliminar si ella misma la creó
    tasks_with_permissions = []
    for task in tasks:
        task.can_delete = (task.created_by_id == request.user.id)
        tasks_with_permissions.append(task)

    # Si es enfermera jefe, obtener enfermeras de su piso/unidad para asignarles tareas
    assignable_nurses = []
    if is_head_nurse and nurse and nurse.job_position:
        unit = nurse.job_position.unit
        department = nurse.job_position.department

        if unit:
            # Enfermeras de la misma unidad
            nurse_staff = MedicalStaff.objects.filter(
                job_position__unit=unit,
                is_active=True,
                user__isnull=False
            ).select_related('user')
        elif department:
            # Enfermeras del mismo departamento
            nurse_staff = MedicalStaff.objects.filter(
                job_position__department=department,
                is_active=True,
                user__isnull=False
            ).select_related('user')
        else:
            nurse_staff = []

        assignable_nurses = [s.user for s in nurse_staff if s.user]

    # Obtener pacientes asignados para el formulario
    assigned_patient_ids = NursePatientAssignment.objects.filter(
        nurse=request.user,
        is_active=True
    ).values_list('patient_id', flat=True)
    patients = Patient.objects.filter(id__in=assigned_patient_ids, is_active=True)

    # Count by status
    pending_count = tasks.filter(status__in=['todo', 'in_progress']).count()
    completed_count = tasks.filter(status='completed').count()

    context.update({
        'title': 'Tareas',
        'active_nav': 'tasks',
        'tasks': tasks_with_permissions,
        'pending_count': pending_count,
        'completed_count': completed_count,
        'assignable_nurses': assignable_nurses,
        'patients': patients,
    })
    return render(request, "nurse/tasks.html", context)


def _nurse_handover_category(staff):
    """Categoria de la enfermera para la entrega de turno. Solo se puede entregar
    entre enfermeras de la misma categoria: 'jefe', 'reception' o 'clinica'."""
    if staff is None:
        return 'clinica'
    from users.models import UserRole
    jp = getattr(staff, 'job_position', None)
    if jp and getattr(jp, 'is_supervisor', False):
        return 'jefe'
    user = getattr(staff, 'user', None)
    try:
        if user and user.has_role(UserRole.RECEPTION):
            return 'reception'
    except Exception:
        pass
    # Tambien por el codigo de rol del cargo
    if jp and getattr(jp, 'role_code', '') == 'RECEPTION':
        return 'reception'
    return 'clinica'


@nurse_required
def nurse_rounds(request):
    """Nurse rounds management view."""
    from django.utils import timezone
    from patients.models import Patient, NursePatientAssignment, CarePlan, NursingNote
    from rooms.models import RoomAllotment, AllotmentStatus
    from staff.models import MedicalStaff, WorkShiftType

    context = get_nurse_context(request)
    context.update({
        'title': 'Rondas',
        'active_nav': 'rounds',
    })

    # Get current nurse info
    nurse = context.get('nurse')
    user = request.user
    now = timezone.now()
    today = now.date()

    # Determine current shift based on time
    current_hour = now.hour
    if 6 <= current_hour < 14:
        shift_name = "Mañana"
        shift_hours = "06:00 - 14:00"
        shift_type = WorkShiftType.MORNING
    elif 14 <= current_hour < 22:
        shift_name = "Tarde"
        shift_hours = "14:00 - 22:00"
        shift_type = WorkShiftType.EVENING
    else:
        shift_name = "Noche"
        shift_hours = "22:00 - 06:00"
        shift_type = WorkShiftType.NIGHT

    context['shift_name'] = shift_name
    context['shift_hours'] = shift_hours

    # Inicio del turno actual (para permitir desmarcar solo lo de este turno)
    from datetime import timedelta
    if 6 <= current_hour < 14:
        shift_start = now.replace(hour=6, minute=0, second=0, microsecond=0)
    elif 14 <= current_hour < 22:
        shift_start = now.replace(hour=14, minute=0, second=0, microsecond=0)
    elif current_hour >= 22:
        shift_start = now.replace(hour=22, minute=0, second=0, microsecond=0)
    else:
        shift_start = (now - timedelta(days=1)).replace(hour=22, minute=0, second=0, microsecond=0)

    # Get patients assigned to this nurse
    assigned_patients = NursePatientAssignment.objects.filter(
        nurse=user,
        is_active=True
    ).select_related('patient')

    # Build patient list with round status and room info
    patients_for_rounds = []
    for assignment in assigned_patients:
        patient = assignment.patient

        # Get room allotment if hospitalized
        room_allotment = RoomAllotment.objects.filter(
            patient=patient,
            status=AllotmentStatus.ACTIVE
        ).select_related('room', 'attending_doctor').first()

        # Get care plans (tasks) for this patient
        care_plans = CarePlan.objects.filter(patient=patient).select_related('completed_by').order_by(
            '-priority', 'scheduled_time', 'created_at'
        )
        total_tasks = care_plans.count()
        completed_tasks = care_plans.filter(is_completed=True).count()
        progress_percent = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0

        # Items del checklist (planes de cuidado reales)
        prio_label = {'high': 'Alta', 'medium': 'Media', 'low': 'Baja'}
        care_plan_items = []
        for cp in care_plans:
            cb_name = ''
            if cp.completed_by:
                cb_name = cp.completed_by.get_full_name() or cp.completed_by.username
            # Solo puede desmarcar lo propio marcado en el turno actual
            can_uncheck = bool(
                cp.is_completed and cp.completed_by_id == user.id
                and cp.completed_at and cp.completed_at >= shift_start
            )
            care_plan_items.append({
                'id': cp.id,
                'title': cp.title,
                'priority': prio_label.get(cp.priority, cp.priority),
                'scheduled': cp.scheduled_time.strftime('%H:%M') if cp.scheduled_time else '',
                'is_completed': cp.is_completed,
                'completed_by': cb_name,
                'completed_at': _fmt_dt(cp.completed_at) if cp.completed_at else '',
                'can_uncheck': can_uncheck,
            })

        # Notas de enfermeria reales del paciente (de esta hospitalizacion)
        _hs_n = _hospitalization_start(patient)
        _notes_qs = NursingNote.objects.filter(patient=patient).select_related('nurse')
        if _hs_n:
            _notes_qs = _notes_qs.filter(created_at__gte=_hs_n)
        notes_items = []
        for nn in _notes_qs.order_by('-created_at')[:30]:
            notes_items.append({
                'author': (nn.nurse.get_full_name() or nn.nurse.username) if nn.nurse else 'Enfermeria',
                'date': _fmt_dt(nn.created_at),
                'type': nn.get_note_type_display() if hasattr(nn, 'get_note_type_display') else '',
                'content': nn.content,
            })

        # Determine round status
        if completed_tasks == total_tasks and total_tasks > 0:
            round_status = 'completado'
        elif completed_tasks > 0:
            round_status = 'en-curso'
        else:
            round_status = 'pendiente'

        # Determine patient condition based on medical_status
        from patients.models import PatientStatus
        if patient.medical_status == PatientStatus.ICU:
            condition = 'critico'
        elif patient.medical_status == PatientStatus.OBSERVATION:
            condition = 'observacion'
        else:
            condition = 'estable'

        # Get diagnosis from medical history (first line or truncated)
        diagnosis_text = patient.medical_history[:100] if patient.medical_history else ""

        # Ultimos signos vitales registrados del paciente
        from records.models import VitalSigns
        lv = VitalSigns.objects.filter(patient=patient)
        if shift_start:
            # solo signos de la hospitalizacion actual
            _hs2 = _hospitalization_start(patient)
            if _hs2:
                lv = lv.filter(recorded_at__gte=_hs2)
        lv = lv.order_by('-recorded_at').first()
        if lv:
            vitals = {
                'hr': lv.heart_rate, 'rr': lv.respiratory_rate,
                'sys': lv.systolic_pressure, 'dia': lv.diastolic_pressure,
                'spo2': lv.spo2,
                'temp': (f"{lv.temperature:.1f}" if lv.temperature is not None else None),
                'taken_at': _fmt_dt(lv.recorded_at),
            }
        else:
            vitals = {'hr': None, 'rr': None, 'sys': None, 'dia': None, 'spo2': None, 'temp': None, 'taken_at': None}

        patient_name = f"{patient.first_name} {patient.last_name}"
        patients_for_rounds.append({
            'id': patient.id,
            'name': patient_name,
            'initials': ''.join([n[0].upper() for n in patient_name.split()[:2]]) if patient_name.strip() else '?',
            'photo': patient.photo.url if patient.photo else '',
            'room': f"Hab. {room_allotment.room.room_number}" if room_allotment else "Sin habitación",
            'bed': (f"Cama {room_allotment.bed_number}" if room_allotment and room_allotment.bed_number else "") if room_allotment else "",
            'room_allotment': room_allotment,
            'diagnosis': diagnosis_text,
            'condition': condition,
            'round_status': round_status,
            'total_tasks': total_tasks,
            'completed_tasks': completed_tasks,
            'progress_percent': int(progress_percent),
            'care_plans': care_plans,
            'care_plan_items': care_plan_items,
            'notes_items': notes_items,
            'vitals': vitals,
        })

    context['patients'] = patients_for_rounds
    context['total_patients'] = len(patients_for_rounds)
    context['completed_rounds'] = len([p for p in patients_for_rounds if p['round_status'] == 'completado'])
    context['rounds_progress_percent'] = int((context['completed_rounds'] / context['total_patients'] * 100) if context['total_patients'] > 0 else 0)

    # Entrega de turno: solo entre enfermeras del MISMO departamento, MISMO piso
    # y MISMA categoria (recepcion<->recepcion, clinica<->clinica, jefe<->jefe).
    department = None
    my_floor = None
    if nurse and nurse.job_position:
        department = nurse.job_position.department
        my_floor = nurse.job_position.floor

    my_category = _nurse_handover_category(nurse) if nurse else 'clinica'
    category_label = {'jefe': 'Enfermera Jefe', 'reception': 'Recepcion', 'clinica': 'Clinica'}.get(my_category, 'Clinica')

    handover_nurses = []
    if department:
        other_nurses = MedicalStaff.objects.filter(
            job_position__department=department,
            staff_type='NURSE',
            is_active=True
        ).exclude(user=user).select_related('user', 'job_position')
        # Mismo piso (si la enfermera actual tiene piso definido en su cargo)
        if my_floor is not None:
            other_nurses = other_nurses.filter(job_position__floor=my_floor)

        for n in other_nurses[:50]:
            # Misma categoria (no se mezclan recepcion/clinica/jefe)
            if _nurse_handover_category(n) != my_category:
                continue

            n_shift = n.work_shift_type if n.work_shift_type else WorkShiftType.ROTATING
            if n_shift == WorkShiftType.ROTATING:
                available = True
            elif n_shift == shift_type:
                available = False  # Ya esta en el mismo turno
            else:
                available = True

            # Etiqueta bajo el nombre: categoria + piso (clara y util)
            shift_label = category_label
            n_floor = n.job_position.floor if n.job_position else None
            if n_floor is not None:
                shift_label += f' · Piso {n_floor}'

            handover_nurses.append({
                'id': n.user_id,  # se entregan los pacientes al USUARIO
                'name': n.user.get_full_name() if n.user else f"{n.first_name} {n.last_name}",
                'initials': ''.join([w[0].upper() for w in (n.user.get_full_name() if n.user else f"{n.first_name} {n.last_name}").split()[:2]]),
                'shift': shift_label,
                'available': available,
            })

    # Pacientes asignados, ronda completa y solicitudes de entrega entrantes
    from patients.models import NursePatientAssignment, CarePlan, ShiftHandover
    assigned_ids = list(NursePatientAssignment.objects.filter(
        nurse=user, is_active=True
    ).values_list('patient_id', flat=True))
    my_assigned_count = len(assigned_ids)
    # Ronda completa = sin cuidados pendientes en sus pacientes
    rounds_complete = (my_assigned_count > 0) and not CarePlan.objects.filter(
        patient_id__in=assigned_ids, is_completed=False
    ).exists()

    incoming = ShiftHandover.objects.filter(
        to_nurse=user, status=ShiftHandover.STATUS_PENDING
    ).select_related('from_nurse').order_by('-created_at')
    incoming_handovers = [{
        'id': h.id,
        'from_name': h.from_nurse.get_full_name() or h.from_nurse.username,
        'count': h.patient_count,
    } for h in incoming]

    context['handover_nurses'] = handover_nurses
    context['my_assigned_count'] = my_assigned_count
    context['my_floor'] = my_floor
    context['my_department_name'] = department.name if department else ''
    context['my_category_label'] = category_label
    context['rounds_complete'] = rounds_complete
    context['incoming_handovers'] = incoming_handovers

    return render(request, "nurse/rounds.html", context)


@nurse_required
@require_http_methods(["POST"])
def api_nurse_handover(request):
    """Entrega de turno: la enfermera clinica transfiere SUS pacientes asignados
    a otra enfermera del mismo departamento y mismo piso que este en turno.
    No requiere que la jefe reasigne: transfiere las asignaciones existentes."""
    import json
    from patients.models import NursePatientAssignment
    from staff.models import MedicalStaff, StaffType
    from users.models import User

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    target_user_id = data.get('nurse_id')
    if not target_user_id:
        return JsonResponse({'success': False, 'error': 'Selecciona una enfermera'}, status=400)

    # Perfil de la enfermera saliente
    try:
        me = MedicalStaff.objects.select_related('job_position').get(user=request.user)
    except MedicalStaff.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'No se encontro tu perfil de enfermeria'}, status=400)

    my_jp = me.job_position
    if not my_jp or not my_jp.department_id:
        return JsonResponse({'success': False, 'error': 'Tu cargo no tiene departamento asignado'}, status=400)

    # Pacientes que tengo asignados (los que voy a entregar)
    my_assignments = NursePatientAssignment.objects.filter(nurse=request.user, is_active=True)
    if not my_assignments.exists():
        return JsonResponse({
            'success': False,
            'error': 'No tienes pacientes asignados para entregar. La enfermera jefe debe asignarte pacientes primero.'
        }, status=400)

    # Perfil de la enfermera entrante (destino)
    try:
        target_staff = MedicalStaff.objects.select_related('job_position', 'user').get(
            user_id=target_user_id, staff_type=StaffType.NURSE, is_active=True
        )
    except MedicalStaff.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Enfermera destino no valida'}, status=404)

    t_jp = target_staff.job_position
    # Validar mismo departamento
    if not t_jp or t_jp.department_id != my_jp.department_id:
        return JsonResponse({
            'success': False,
            'error': 'Solo puedes entregar el turno a una enfermera de tu mismo departamento.'
        }, status=400)
    # Validar mismo piso (si ambos cargos tienen piso definido)
    if my_jp.floor is not None and t_jp.floor is not None and t_jp.floor != my_jp.floor:
        return JsonResponse({
            'success': False,
            'error': 'Solo puedes entregar el turno a una enfermera del mismo piso.'
        }, status=400)
    # Validar misma categoria: recepcion<->recepcion, clinica<->clinica, jefe<->jefe
    cat_labels = {'jefe': 'enfermera jefe', 'reception': 'enfermera de recepcion', 'clinica': 'enfermera clinica'}
    my_cat = _nurse_handover_category(me)
    target_cat = _nurse_handover_category(target_staff)
    if my_cat != target_cat:
        return JsonResponse({
            'success': False,
            'error': f'Solo puedes entregar el turno a otra {cat_labels.get(my_cat, "enfermera")} '
                     f'(no a una {cat_labels.get(target_cat, "enfermera")}).'
        }, status=400)

    target_user = target_staff.user

    # No se puede entregar el turno sin finalizar la ronda: no debe haber
    # planes de cuidado pendientes en sus pacientes asignados.
    from patients.models import CarePlan, ShiftHandover
    patient_ids = list(my_assignments.values_list('patient_id', flat=True))
    pending_care = CarePlan.objects.filter(
        patient_id__in=patient_ids, is_completed=False
    ).exists()
    if pending_care:
        return JsonResponse({
            'success': False,
            'error': 'Debes finalizar tu ronda antes de entregar el turno (tienes cuidados pendientes).'
        }, status=400)

    # Crear la SOLICITUD de entrega (pendiente). La enfermera entrante debe
    # aceptarla ("recibir turno") para que se transfieran los pacientes.
    ShiftHandover.objects.filter(
        from_nurse=request.user, status=ShiftHandover.STATUS_PENDING
    ).update(status=ShiftHandover.STATUS_CANCELLED)
    handover = ShiftHandover.objects.create(
        from_nurse=request.user,
        to_nurse=target_user,
        status=ShiftHandover.STATUS_PENDING,
        patient_count=len(patient_ids),
    )

    # Notificar a la enfermera entrante para que acepte
    try:
        from ui.models import Notification, NotificationType
        Notification.create_notification(
            user=target_user,
            title='Solicitud de entrega de turno',
            message=f'{request.user.get_full_name() or request.user.username} quiere entregarte el turno '
                    f'({len(patient_ids)} paciente(s)). Acepta para recibirlo.',
            notification_type=NotificationType.PATIENT,
            icon='users',
            link='/enfermera/rondas/',
        )
    except Exception:
        pass

    return JsonResponse({
        'success': True,
        'pending': True,
        'target': target_user.get_full_name() or target_user.username,
        'message': f'Solicitud enviada a {target_user.get_full_name() or target_user.username}. '
                   f'Debe aceptar (recibir turno) para completar la entrega.',
    })


@nurse_required
@require_http_methods(["POST"])
def api_nurse_handover_respond(request):
    """La enfermera entrante acepta ('recibir turno') o rechaza una solicitud.
    Al aceptar, se transfieren los pacientes de la saliente a ella."""
    import json
    from patients.models import NursePatientAssignment, ShiftHandover

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    handover_id = data.get('handover_id')
    action = data.get('action')  # 'accept' | 'reject'
    if not handover_id or action not in ('accept', 'reject'):
        return JsonResponse({'success': False, 'error': 'Datos invalidos'}, status=400)

    try:
        handover = ShiftHandover.objects.select_related('from_nurse', 'to_nurse').get(
            pk=handover_id, to_nurse=request.user, status=ShiftHandover.STATUS_PENDING
        )
    except ShiftHandover.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Solicitud no encontrada o ya respondida'}, status=404)

    from ui.models import Notification, NotificationType
    from_user = handover.from_nurse
    now = timezone.now()

    if action == 'reject':
        handover.status = ShiftHandover.STATUS_REJECTED
        handover.responded_at = now
        handover.save(update_fields=['status', 'responded_at'])
        try:
            Notification.create_notification(
                user=from_user,
                title='Entrega de turno rechazada',
                message=f'{request.user.get_full_name() or request.user.username} rechazo recibir tu turno.',
                notification_type=NotificationType.PATIENT, icon='x', link='/enfermera/rondas/',
            )
        except Exception:
            pass
        return JsonResponse({'success': True, 'rejected': True})

    # Aceptar: transferir los pacientes activos de la saliente a la entrante
    patient_ids = list(NursePatientAssignment.objects.filter(
        nurse=from_user, is_active=True
    ).values_list('patient_id', flat=True))
    transferred = 0
    for pid in patient_ids:
        NursePatientAssignment.objects.filter(nurse=request.user, patient_id=pid).delete()
        NursePatientAssignment.objects.filter(nurse=from_user, patient_id=pid).delete()
        NursePatientAssignment.objects.create(nurse=request.user, patient_id=pid, is_active=True)
        transferred += 1

    handover.status = ShiftHandover.STATUS_ACCEPTED
    handover.responded_at = now
    handover.patient_count = transferred
    handover.save(update_fields=['status', 'responded_at', 'patient_count'])

    try:
        Notification.create_notification(
            user=from_user,
            title='Turno entregado',
            message=f'{request.user.get_full_name() or request.user.username} recibio tu turno '
                    f'({transferred} paciente(s)). Tu turno ha finalizado.',
            notification_type=NotificationType.PATIENT, icon='check', link='/enfermera/rondas/',
        )
    except Exception:
        pass

    return JsonResponse({
        'success': True, 'accepted': True, 'transferred': transferred,
        'from': from_user.get_full_name() or from_user.username,
    })


@nurse_required
def nurse_reception(request):
    """Asignacion de pacientes a enfermeras. Funcion exclusiva de la enfermera jefe."""
    from django.contrib import messages
    from patients.models import NursePatientAssignment
    from users.models import User

    context = get_nurse_context(request)
    is_supervisor = context.get('is_supervisor', False)

    # Solo la enfermera jefe (supervisora) puede entrar y gestionar asignaciones
    if not is_supervisor:
        return redirect('nurse-dashboard')

    can_manage_assignments = True

    # Handle POST request to assign/unassign patients to nurses
    if request.method == 'POST' and can_manage_assignments:
        action = request.POST.get('action')
        patient_id = request.POST.get('patient_id')
        nurse_id = request.POST.get('nurse_id')

        if action == 'assign' and patient_id and nurse_id:
            try:
                patient = Patient.objects.get(id=patient_id)
                nurse = User.objects.get(id=nurse_id)
                # Un paciente tiene una sola enfermera: se borran asignaciones previas
                # (respeta la unicidad nurse-patient-is_active) y se crea la nueva.
                NursePatientAssignment.objects.filter(patient=patient).delete()
                NursePatientAssignment.objects.create(
                    nurse=nurse, patient=patient, is_active=True
                )
                messages.success(request, f'Paciente {patient.first_name} asignado a {nurse.get_full_name()}')
            except (Patient.DoesNotExist, User.DoesNotExist):
                messages.error(request, 'Paciente o enfermera no encontrado')

        elif action == 'unassign' and patient_id:
            NursePatientAssignment.objects.filter(patient_id=patient_id).delete()
            messages.success(request, 'Asignación removida')

        return redirect('nurse-reception')

    from rooms.models import RoomAllotment, AllotmentStatus
    from staff.models import MedicalStaff, StaffType

    # Departamento(s) y piso de la enfermera jefe (de su cargo)
    nurse_staff = context.get('nurse')
    jp = nurse_staff.job_position if nurse_staff else None
    nurse_dept_ids = set()
    nurse_floor = None
    if jp:
        if jp.department_id:
            nurse_dept_ids.add(jp.department_id)
        if jp.unit_id and jp.unit and jp.unit.department_id:
            nurse_dept_ids.add(jp.unit.department_id)
        nurse_floor = jp.floor

    # Solo pacientes HOSPITALIZADOS en el departamento (y piso) de la jefe
    allots = RoomAllotment.objects.filter(
        status=AllotmentStatus.ACTIVE
    ).select_related('patient', 'room', 'department')
    if nurse_dept_ids:
        allots = allots.filter(department_id__in=nurse_dept_ids)
    else:
        allots = allots.none()
    if nurse_floor is not None:
        allots = allots.filter(room__floor=nurse_floor)
    allots = allots.order_by('patient__last_name', 'patient__first_name')

    dept_patient_ids = [a.patient_id for a in allots]

    # Enfermeras clinicas asignables: del mismo departamento y piso de la jefe,
    # que tengan turno, piso y departamento definidos en su cargo.
    # Se excluye a la propia jefe y a otras supervisoras.
    nurse_staff_qs = MedicalStaff.objects.select_related('user', 'job_position').filter(
        staff_type=StaffType.NURSE, is_active=True, user__isnull=False, user__is_active=True,
        job_position__is_supervisor=False,            # no jefes (ni ella misma)
        job_position__department__isnull=False,       # debe tener departamento
        job_position__floor__isnull=False,            # debe tener piso
        job_position__shift_start_time__isnull=False, # debe tener turno definido
        job_position__shift_end_time__isnull=False,
    ).exclude(user=request.user)
    if nurse_dept_ids:
        nurse_staff_qs = nurse_staff_qs.filter(
            Q(job_position__department_id__in=nurse_dept_ids) |
            Q(job_position__unit__department_id__in=nurse_dept_ids)
        )
    else:
        nurse_staff_qs = nurse_staff_qs.none()
    if nurse_floor is not None:
        nurse_staff_qs = nurse_staff_qs.filter(job_position__floor=nurse_floor)
    nurses = [s.user for s in nurse_staff_qs.distinct() if s.user]
    nurses.sort(key=lambda u: ((u.first_name or '').lower(), (u.last_name or '').lower()))

    # Asignaciones activas (solo de pacientes del departamento)
    assignments = NursePatientAssignment.objects.filter(
        is_active=True, patient_id__in=dept_patient_ids
    ).select_related('nurse', 'patient')
    patient_nurse_map = {a.patient_id: a.nurse for a in assignments}

    # Separar en secciones: asignados y sin asignar
    assigned_list = []
    unassigned_patients = []
    for a in allots:
        if a.patient_id in patient_nurse_map:
            assigned_list.append({
                'patient': a.patient,
                'nurse': patient_nurse_map[a.patient_id],
                'room': a.room,
                'bed_number': a.bed_number,
            })
        else:
            a.patient.room_obj = a.room
            a.patient.bed_number = a.bed_number
            unassigned_patients.append(a.patient)

    # Conteo de pacientes por enfermera (en el departamento)
    nurse_patient_counts = {}
    for a in assignments:
        nurse_patient_counts[a.nurse_id] = nurse_patient_counts.get(a.nurse_id, 0) + 1

    context.update({
        'title': 'Asignar Pacientes a Enfermeras',
        'active_nav': 'reception',
        'unassigned_patients': unassigned_patients,
        'assigned_list': assigned_list,
        'nurses': nurses,
        'patient_nurse_map': patient_nurse_map,
        'nurse_patient_counts': nurse_patient_counts,
        'assignments': assignments,
        'can_manage_assignments': can_manage_assignments,
        'dept_name': jp.department.name if jp and jp.department_id else '',
        'nurse_floor': nurse_floor,
    })
    return render(request, "nurse/reception.html", context)


@nurse_required
def nurse_appointments(request):
    """Nurse appointments management view."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Citas',
        'active_nav': 'appointments',
    })
    return render(request, "nurse/appointments.html", context)


@nurse_required
def nurse_citas_nueva(request):
    """Nurse view for creating a new appointment."""
    from staff.models import Doctor
    from patients.models import Patient
    from departments.models import Department
    from ui.models import GeneralSettings

    doctors = Doctor.objects.select_related('user', 'job_position__department').filter(is_active=True)
    departments = Department.objects.filter(is_active=True).order_by('name')
    patients = Patient.objects.all().order_by('first_name', 'last_name')[:500]
    hospital_settings = GeneralSettings.load()

    # Appointment types
    appointment_types = [
        ('checkup', 'Check-up'),
        ('consultation', 'Consulta'),
        ('followup', 'Seguimiento'),
        ('emergency', 'Emergencia'),
        ('procedure', 'Procedimiento'),
    ]

    # Duration options
    durations = [
        (15, '15 minutos'),
        (30, '30 minutos'),
        (45, '45 minutos'),
        (60, '60 minutos'),
        (90, '90 minutos'),
    ]

    # Time slots based on hospital settings
    open_hour = hospital_settings.appointments_open_hour or 8
    close_hour = hospital_settings.appointments_close_hour or 18
    time_slots = []
    for hour in range(open_hour, close_hour + 1):
        for minute in [0, 30]:
            if hour == close_hour and minute == 30:
                continue
            time_slots.append(f"{hour:02d}:{minute:02d}")

    context = get_nurse_context(request)
    context.update({
        'title': 'Nueva Cita',
        'active_nav': 'nueva_cita',
        'doctors': doctors,
        'departments': departments,
        'patients': patients,
        'appointment_types': appointment_types,
        'durations': durations,
        'time_slots': time_slots,
        'hospital_settings': hospital_settings,
    })
    return render(request, "nurse/citas/nueva.html", context)


@nurse_required
def nurse_citas_solicitudes(request):
    """Nurse view for appointment requests."""
    from appointments.models import AppointmentRequest, AppointmentRequestStatus
    from ui.models import GeneralSettings

    hospital_settings = GeneralSettings.load()

    # Get filter from query params
    status_filter = request.GET.get('status', 'pending')

    pending = AppointmentRequest.objects.filter(
        status=AppointmentRequestStatus.PENDING
    ).select_related('patient', 'preferred_doctor__user').order_by('-created_at')

    approved = AppointmentRequest.objects.filter(
        status=AppointmentRequestStatus.APPROVED
    ).select_related('patient', 'preferred_doctor__user', 'reviewed_by').order_by('-reviewed_at')[:50]

    rejected = AppointmentRequest.objects.filter(
        status=AppointmentRequestStatus.REJECTED
    ).select_related('patient', 'preferred_doctor__user', 'reviewed_by').order_by('-reviewed_at')[:50]

    # Determine which requests to show based on filter
    if status_filter == 'approved':
        requests = approved
    elif status_filter == 'rejected':
        requests = rejected
    else:
        requests = pending

    context = get_nurse_context(request)
    context.update({
        'title': 'Solicitudes de Citas',
        'active_nav': 'solicitudes',
        'requests': requests,
        'pending_requests': pending,
        'approved_requests': approved,
        'rejected_requests': rejected,
        'pending_count': pending.count(),
        'approved_count': approved.count(),
        'rejected_count': rejected.count(),
        'status_filter': status_filter,
        'hospital_settings': hospital_settings,
    })
    return render(request, "nurse/citas/solicitudes.html", context)


@nurse_required
def nurse_messages(request):
    """Nurse messages/communication view."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Mensajes',
        'active_nav': 'messages',
    })
    return render(request, "nurse/messages.html", context)


@nurse_required
def nurse_profile(request):
    """Nurse profile view."""
    from audit.models import AccessLog, ActivityLog
    context = get_nurse_context(request)

    # Build real recent activity (same approach as admin profile)
    access_logs = AccessLog.objects.filter(user=request.user).order_by('-created_at')[:10]
    activity_logs = ActivityLog.objects.filter(user=request.user).order_by('-created_at')[:10]

    recent_activity = []
    for log in access_logs:
        icon_type = 'login' if log.action == 'LOGIN' else ('failed' if log.action == 'FAILED' else 'logout')
        title_map = {'LOGIN': 'Inicio de sesión', 'FAILED': 'Intento de acceso fallido', 'LOGOUT': 'Cierre de sesión'}
        recent_activity.append({
            'type': icon_type,
            'title': title_map.get(log.action, log.get_action_display() if hasattr(log, 'get_action_display') else log.action),
            'description': f'IP: {log.ip_address or "Desconocida"}',
            'time': log.created_at,
        })

    action_labels = {
        'CREATE_PATIENT': 'Paciente registrado', 'UPDATE_PATIENT': 'Paciente actualizado',
        'DELETE_PATIENT': 'Paciente eliminado',
        'CREATE_APPOINTMENT': 'Cita creada', 'UPDATE_APPOINTMENT': 'Cita actualizada',
        'CANCEL_APPOINTMENT': 'Cita cancelada',
        'REJECT_APPOINTMENT_REQUEST': 'Solicitud de cita rechazada',
        'APPROVE_APPOINTMENT_REQUEST': 'Solicitud de cita aprobada',
        'CREATE_APPOINTMENT_REQUEST': 'Solicitud de cita creada',
        'CREATE_CHARGE': 'Cargo creado', 'CREATE_INVOICE': 'Factura creada',
        'CREATE_ALLOTMENT': 'Asignación de habitación', 'DISCHARGE_PATIENT': 'Paciente dado de alta',
        'UPDATE_ALLOTMENT': 'Asignación actualizada', 'DELETE_ALLOTMENT': 'Asignación eliminada',
        'REGISTER_EMERGENCY_VISIT': 'Visita de emergencia registrada',
        'CREATE_EMERGENCY_TRIAGE': 'Triage de emergencia registrado',
        'EMERGENCY_VISIT_WAITING': 'Paciente en espera (emergencias)',
        'EMERGENCY_VISIT_CALL_PATIENT': 'Paciente llamado (emergencias)',
        'EMERGENCY_VISIT_START_CONSULTATION': 'Consulta de emergencia iniciada',
        'UPDATE_PROFILE': 'Perfil actualizado', 'CHANGE_PASSWORD': 'Contraseña cambiada',
        'PROFILE_UPDATE': 'Perfil actualizado', 'PASSWORD_CHANGE': 'Contraseña cambiada',
        'PHOTO_UPDATE': 'Foto de perfil actualizada',
    }
    spanish_words = {
        'create': 'creó', 'update': 'actualizó', 'delete': 'eliminó', 'register': 'registró',
        'reject': 'rechazó', 'approve': 'aprobó', 'cancel': 'canceló', 'emergency': 'emergencia',
        'triage': 'triage', 'visit': 'visita', 'appointment': 'cita', 'request': 'solicitud',
        'patient': 'paciente', 'charge': 'cargo', 'invoice': 'factura', 'allotment': 'asignación',
    }
    for log in activity_logs:
        icon_type = 'profile' if 'profile' in log.action.lower() else ('password' if 'password' in log.action.lower() else 'security')
        key = (log.action or '').upper()
        if key in action_labels:
            label = action_labels[key]
        else:
            # Translate word-by-word as a fallback so nothing shows in English
            label = ' '.join(spanish_words.get(w.lower(), w.lower()) for w in (log.action or '').split('_')).capitalize()
        recent_activity.append({
            'type': icon_type,
            'title': label,
            'description': (log.details or {}).get('description', '') if isinstance(log.details, dict) else '',
            'time': log.created_at,
        })
    recent_activity.sort(key=lambda x: x['time'], reverse=True)
    recent_activity = recent_activity[:10]

    context.update({
        'title': 'Mi Perfil',
        'active_nav': 'profile',
        'recent_activity': recent_activity,
    })
    return render(request, "nurse/profile.html", context)


@nurse_required
def api_nurse_profile_photo(request):
    """API endpoint to upload the nurse/reception profile photo."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    from staff.models import MedicalStaff
    try:
        nurse = MedicalStaff.objects.get(user=request.user)
    except MedicalStaff.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Perfil no encontrado'}, status=404)

    try:
        photo = request.FILES.get('photo')
        if not photo:
            return JsonResponse({'success': False, 'error': 'No se seleccionó ninguna imagen'}, status=400)

        allowed_types = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
        if photo.content_type not in allowed_types:
            return JsonResponse({'success': False, 'error': 'Tipo de archivo no permitido. Use JPG, PNG, GIF o WEBP.'}, status=400)

        if photo.size > 5 * 1024 * 1024:
            return JsonResponse({'success': False, 'error': 'El archivo es demasiado grande. Máximo 5MB.'}, status=400)

        if nurse.photo:
            nurse.photo.delete(save=False)

        from django.core.files.storage import default_storage
        import os
        ext = os.path.splitext(photo.name)[1]
        filename = f"staff_photos/staff_{nurse.pk}{ext}"
        saved_name = default_storage.save(filename, photo)
        MedicalStaff.objects.filter(pk=nurse.pk).update(photo=saved_name)
        nurse.refresh_from_db()

        return JsonResponse({
            'success': True,
            'message': 'Foto actualizada exitosamente',
            'photo_url': nurse.photo.url if nurse.photo else None,
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@nurse_required
def nurse_settings(request):
    """Nurse settings view."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Ajustes',
        'active_nav': 'settings',
    })
    return render(request, "nurse/settings.html", context)


@nurse_required
def nurse_support(request):
    """Nurse support center view."""
    from ui.models import SupportTicket, SupportFAQ
    context = get_nurse_context(request)
    context.update({
        'title': 'Centro de Soporte',
        'active_nav': 'support',
        'tickets': SupportTicket.objects.filter(created_by=request.user).order_by('-created_at'),
        'faqs': SupportFAQ.objects.filter(is_active=True).filter(
            Q(target_role='') | Q(target_role='NURSE')
        ),
    })
    return render(request, "nurse/support.html", context)


@nurse_required
def nurse_notes(request):
    """Nurse notes/documentation view."""
    from patients.models import NursePatientAssignment, CarePlan, NursingNote
    from django.db.models import Prefetch, Case, When, IntegerField
    from django.utils import timezone
    from departments.models import UnitPost
    from staff.models import MedicalStaff
    from datetime import datetime

    # Check if nurse is currently on shift
    is_on_shift = False
    nurse_staff = None
    try:
        nurse_staff = MedicalStaff.objects.select_related('job_position').get(user=request.user)
        if nurse_staff.job_position:
            job = nurse_staff.job_position
            if job.shift_start_time and job.shift_end_time:
                now = timezone.now()
                # Make sure we have the local time
                if timezone.is_aware(now):
                    now = timezone.localtime(now).time()
                else:
                    now = now.time()
                start = job.shift_start_time
                end = job.shift_end_time
                # Handle overnight shifts (e.g., 22:00 - 06:00)
                if start <= end:
                    is_on_shift = start <= now <= end
                else:
                    is_on_shift = now >= start or now <= end
            else:
                # No specific shift defined, assume always on shift
                is_on_shift = True
        else:
            is_on_shift = True
    except MedicalStaff.DoesNotExist:
        is_on_shift = True

    # Get patients assigned to this nurse via NursePatientAssignment
    assigned_patient_ids = set()
    if is_on_shift:
        assigned_patient_ids = set(
            NursePatientAssignment.objects.filter(
                nurse=request.user,
                is_active=True
            ).values_list('patient_id', flat=True)
        )

        # También incluir pacientes en puestos URPA/recuperación donde la enfermera está asignada
        if nurse_staff:
            post_patient_ids = set(UnitPost.objects.filter(
                assigned_nurse=nurse_staff,
                current_patient__isnull=False
            ).values_list('current_patient_id', flat=True))
            assigned_patient_ids = assigned_patient_ids.union(post_patient_ids)

    # Order care plans by priority (high=1, medium=2, low=3) then by scheduled time
    care_plan_order = Case(
        When(priority='high', then=1),
        When(priority='medium', then=2),
        When(priority='low', then=3),
        default=2,
        output_field=IntegerField()
    )

    patients = Patient.objects.filter(
        id__in=assigned_patient_ids,
        is_active=True
    ).prefetch_related(
        Prefetch(
            'care_plans',
            queryset=CarePlan.objects.filter(is_completed=False).annotate(
                priority_order=care_plan_order
            ).order_by('priority_order', 'scheduled_time')
        )
    ).order_by("first_name", "last_name")

    # Get all nursing notes for assigned patients (solo de la hospitalizacion actual de cada uno)
    from rooms.models import RoomAllotment, AllotmentStatus
    from django.db.models import Q as _QNotes
    _starts = {a.patient_id: a.allotment_date for a in RoomAllotment.objects.filter(
        patient_id__in=assigned_patient_ids, status=AllotmentStatus.ACTIVE)}
    _nq = _QNotes()
    for _pid in assigned_patient_ids:
        _s = _starts.get(_pid)
        _nq |= (_QNotes(patient_id=_pid, created_at__gte=_s) if _s else _QNotes(patient_id=_pid))
    if assigned_patient_ids:
        nursing_notes = NursingNote.objects.filter(_nq).select_related('patient', 'nurse').order_by('-created_at')[:50]
    else:
        nursing_notes = NursingNote.objects.none()

    # Calculate stats
    today = timezone.now().date()
    my_notes_today = NursingNote.objects.filter(
        nurse=request.user,
        created_at__date=today
    ).count()

    # Es supervisora (jefe): determina sobre que pacientes maneja los planes.
    from staff.models import MedicalStaff
    is_supervisor = bool(nurse_staff and nurse_staff.job_position and nurse_staff.job_position.is_supervisor)

    # Pacientes para los planes: jefe = todo su piso/departamento; clinica = los suyos.
    plan_patient_ids = set(assigned_patient_ids)
    if is_supervisor and nurse_staff and nurse_staff.job_position:
        jp = nurse_staff.job_position
        dept_ids = set()
        if jp.department_id:
            dept_ids.add(jp.department_id)
        if jp.unit_id and jp.unit and jp.unit.department_id:
            dept_ids.add(jp.unit.department_id)
        from rooms.models import RoomAllotment, AllotmentStatus
        _allots = RoomAllotment.objects.filter(status=AllotmentStatus.ACTIVE)
        if dept_ids:
            _allots = _allots.filter(department_id__in=dept_ids)
        else:
            _allots = _allots.none()
        if jp.floor is not None:
            _allots = _allots.filter(room__floor=jp.floor)
        plan_patient_ids = set(_allots.values_list('patient_id', flat=True))

    care_plans_completed = CarePlan.objects.filter(
        patient_id__in=plan_patient_ids, is_completed=True
    ).count()

    care_plans_pending = CarePlan.objects.filter(
        patient_id__in=plan_patient_ids, is_completed=False
    ).count()

    patients_count = len(plan_patient_ids)

    # Planes de cuidado para la seccion (sin limite: se paginan en el cliente)
    shift_care_plans = CarePlan.objects.filter(
        patient_id__in=plan_patient_ids
    ).select_related('patient').annotate(
        priority_order=care_plan_order
    ).order_by('is_completed', 'priority_order', 'scheduled_time')

    # Get surgeries with ANY surgical notes for assigned patients
    from surgery.models import Surgery
    from django.db.models import Q
    surgery_notes = Surgery.objects.filter(
        patient_id__in=assigned_patient_ids
    ).filter(
        Q(postop_notes__isnull=False) & ~Q(postop_notes='') |
        Q(intraop_notes__isnull=False) & ~Q(intraop_notes='') |
        Q(anesthesia_notes__isnull=False) & ~Q(anesthesia_notes='') |
        Q(preop_notes__isnull=False) & ~Q(preop_notes='')
    ).select_related(
        'patient', 'surgeon__user', 'operating_room'
    ).order_by('-scheduled_date', '-actual_end')[:20]

    # Calculate days since surgery and mark which notes each surgery has
    for surgery in surgery_notes:
        if surgery.actual_end:
            surgery.days_postop = (today - surgery.actual_end.date()).days
        elif surgery.scheduled_date:
            surgery.days_postop = (today - surgery.scheduled_date).days
        else:
            surgery.days_postop = None
        # Mark which notes are available
        surgery.has_postop = bool(surgery.postop_notes)
        surgery.has_intraop = bool(surgery.intraop_notes)
        surgery.has_anesthesia = bool(surgery.anesthesia_notes)
        surgery.has_preop = bool(surgery.preop_notes)

    # Para la enfermera jefe: pacientes a los que puede crear planes de cuidado =
    # TODOS los hospitalizados de su mismo departamento y piso (no solo los suyos).
    care_plan_patients = patients
    if is_supervisor and nurse_staff and nurse_staff.job_position:
        jp = nurse_staff.job_position
        dept_ids = set()
        if jp.department_id:
            dept_ids.add(jp.department_id)
        if jp.unit_id and jp.unit and jp.unit.department_id:
            dept_ids.add(jp.unit.department_id)
        from rooms.models import RoomAllotment, AllotmentStatus
        allots = RoomAllotment.objects.filter(status=AllotmentStatus.ACTIVE)
        if dept_ids:
            allots = allots.filter(department_id__in=dept_ids)
        else:
            allots = allots.none()
        if jp.floor is not None:
            allots = allots.filter(room__floor=jp.floor)
        cp_ids = list(allots.values_list('patient_id', flat=True))
        care_plan_patients = Patient.objects.filter(
            id__in=cp_ids, is_active=True
        ).order_by('first_name', 'last_name')

    context = get_nurse_context(request)
    context.update({
        'title': 'Notas de Enfermería',
        'active_nav': 'notes',
        'patients': patients,
        'care_plan_patients': care_plan_patients,
        'nursing_notes': nursing_notes,
        'my_notes_today': my_notes_today,
        'care_plans_completed': care_plans_completed,
        'care_plans_pending': care_plans_pending,
        'patients_count': patients_count,
        'shift_care_plans': shift_care_plans,
        'is_supervisor': is_supervisor,
        'surgery_notes': surgery_notes,
        'is_on_shift': is_on_shift,
    })
    return render(request, "nurse/notes.html", context)


@nurse_required
def nurse_alerts(request):
    """Nurse alerts and emergencies view with IoT integration."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Alertas y Emergencias',
        'active_nav': 'alerts',
    })
    return render(request, "nurse/alerts.html", context)


@nurse_required
def nurse_tasks_page(request):
    """Nurse tasks management page."""
    from patients.models import NurseTask, NursePatientAssignment, Patient
    from staff.models import MedicalStaff
    from django.db.models import Case, When, IntegerField

    # Check if nurse is supervisor
    is_supervisor = False
    try:
        staff_profile = MedicalStaff.objects.select_related('job_position').get(user=request.user)
        if staff_profile.job_position and staff_profile.job_position.is_supervisor:
            is_supervisor = True
    except MedicalStaff.DoesNotExist:
        pass

    # Get tasks assigned to current user
    nurse_tasks = NurseTask.objects.filter(
        assigned_to=request.user
    ).select_related('patient', 'created_by').order_by(
        Case(
            When(status='in_progress', then=0),
            When(status='todo', then=1),
            When(status='completed', then=2),
            default=1,
            output_field=IntegerField()
        ),
        '-priority',
        'due_date'
    )

    # Get assigned patients for patient dropdown
    assigned_patient_ids = list(
        NursePatientAssignment.objects.filter(
            nurse=request.user,
            is_active=True
        ).values_list('patient_id', flat=True)
    )
    patients = Patient.objects.filter(id__in=assigned_patient_ids, is_active=True).order_by('first_name', 'last_name')

    # Get list of nurses for assignment dropdown (only if supervisor)
    assignable_nurses = []
    if is_supervisor:
        from users.models import User, UserRole
        assignable_nurses = User.objects.filter(
            role__code__in=[UserRole.NURSE, UserRole.HEAD_NURSE],
            is_active=True
        ).order_by('first_name', 'last_name')

    context = get_nurse_context(request)
    context.update({
        'title': 'Tareas',
        'active_nav': 'tasks',
        'nurse_tasks': nurse_tasks,
        'patients': patients,
        'is_supervisor': is_supervisor,
        'assignable_nurses': assignable_nurses,
    })
    return render(request, "nurse/tasks.html", context)


@nurse_required
def nurse_iot_monitor(request):
    """Nurse IoT monitoring dashboard (MAX30102 + AD8232 sensors)."""
    from records.models import IoTDevice, VitalSigns
    from patients.models import Patient
    from django.utils import timezone

    # Handle POST request to assign patient to device
    if request.method == 'POST':
        device_id = request.POST.get('device_id')
        patient_id = request.POST.get('patient_id')
        if device_id and patient_id:
            try:
                device = IoTDevice.objects.get(id=device_id)
                if patient_id == 'none':
                    device.assigned_patient = None
                else:
                    patient = Patient.objects.get(id=patient_id)
                    device.assigned_patient = patient
                device.save()
            except (IoTDevice.DoesNotExist, Patient.DoesNotExist):
                pass

    # Get IoT devices
    devices = IoTDevice.objects.select_related('assigned_patient').filter(is_active=True)

    # Get all patients for assignment dropdown
    patients = Patient.objects.all().order_by('first_name', 'last_name')

    # Get recent vital signs (last 24 hours)
    since = timezone.now() - timezone.timedelta(hours=24)
    recent_vitals = VitalSigns.objects.filter(
        recorded_at__gte=since
    ).select_related('patient', 'iot_device').order_by('-recorded_at')[:50]

    context = get_nurse_context(request)
    context.update({
        'title': 'Monitor IoT',
        'active_nav': 'iot_monitor',
        'devices': devices,
        'patients': patients,
        'recent_vitals': recent_vitals,
    })
    return render(request, "nurse/iot_monitor.html", context)


@nurse_required
def nurse_beds(request):
    """Nurse beds/rooms management view."""
    from rooms.models import Room, RoomAllotment, RoomStatus, RoomType, AllotmentStatus

    context = get_nurse_context(request)

    # Get all active rooms with their allotments
    rooms = Room.objects.select_related('department').filter(
        is_active=True
    ).order_by('floor', 'room_number')

    # Get ALL allotments for the table (active + discharged history), like admin
    all_allotments = RoomAllotment.objects.select_related(
        'room', 'patient', 'attending_doctor__user', 'department'
    ).order_by('-allotment_date')

    # Active allotments only (used for room occupancy calculations)
    active_allotments = [a for a in all_allotments if a.status == AllotmentStatus.ACTIVE]

    # Check which patients are in surgery/recovery (same as admin view)
    from surgery.models import Surgery, SurgeryStatus
    from patients.models import PatientLocation

    surgery_states = [
        SurgeryStatus.IN_PREOP, SurgeryStatus.IN_TRANSFER, SurgeryStatus.IN_OR,
        SurgeryStatus.IN_URPA, SurgeryStatus.PREOP, SurgeryStatus.RECOVERY
    ]
    patients_in_surgery = set(
        Surgery.objects.filter(status__in=surgery_states).values_list('patient_id', flat=True)
    )

    # Add location status to each allotment (only active patients can be "away")
    for allotment in all_allotments:
        allotment.patient_away = False
        allotment.away_location = None
        allotment.in_surgery = False

        if allotment.status != AllotmentStatus.ACTIVE:
            continue

        if allotment.patient_id in patients_in_surgery:
            surgery = Surgery.objects.filter(
                patient_id=allotment.patient_id,
                status__in=surgery_states
            ).first()
            if surgery:
                allotment.in_surgery = True
                allotment.patient_away = True
                status_locations = {
                    SurgeryStatus.IN_PREOP: 'Preop',
                    SurgeryStatus.PREOP: 'Preop',
                    SurgeryStatus.IN_TRANSFER: 'Traslado',
                    SurgeryStatus.IN_OR: 'Quirofano',
                    SurgeryStatus.IN_URPA: 'URPA',
                    SurgeryStatus.RECOVERY: 'URPA',
                }
                allotment.surgery_location = status_locations.get(surgery.status, 'Cirugia')
                allotment.away_location = allotment.surgery_location
        else:
            allotment.in_surgery = False
            # Check patient's current_location field
            if allotment.patient.current_location and allotment.patient.current_location != PatientLocation.ROOM:
                allotment.patient_away = True
                location_short = {
                    PatientLocation.LAB: 'Lab',
                    PatientLocation.IMAGING: 'Imagenes',
                    PatientLocation.THERAPY: 'Terapia',
                    PatientLocation.CONSULTATION: 'Consulta',
                    PatientLocation.EMERGENCY: 'Emergencias',
                    PatientLocation.OTHER: 'Fuera',
                }
                allotment.away_location = location_short.get(allotment.patient.current_location, 'Fuera')

    # Calculate stats
    total_rooms = rooms.count()
    total_capacity = sum(r.capacity for r in rooms)
    total_occupied = sum(r.occupied_beds for r in rooms)
    available_beds = total_capacity - total_occupied

    # Count by room type
    icu_rooms = rooms.filter(room_type=RoomType.ICU)
    icu_capacity = sum(r.capacity for r in icu_rooms)
    icu_occupied = sum(r.occupied_beds for r in icu_rooms)

    # Build room data with occupancy info
    rooms_data = []
    for room in rooms:
        # Get allotments for this room
        room_allotments = [a for a in active_allotments if a.room_id == room.id]

        rooms_data.append({
            'id': room.id,
            'room_number': room.room_number,
            'floor': room.floor,
            'room_type': room.room_type,
            'get_room_type_display': room.get_room_type_display(),
            'capacity': room.capacity,
            'occupied_beds': room.occupied_beds,
            'available_beds': room.available_beds,
            'status': room.status,
            'get_status_display': room.get_status_display(),
            'price_per_day': room.price_per_day,
            'department': room.department,
            'allotments': room_allotments,
            'is_full': room.occupied_beds >= room.capacity,
        })

    context.update({
        'title': 'Camas / Habitaciones',
        'active_nav': 'beds',
        'rooms': rooms_data,
        'allotments': active_allotments,
        'stats': {
            'total_rooms': total_rooms,
            'total_capacity': total_capacity,
            'total_occupied': total_occupied,
            'available_beds': available_beds,
            'occupancy_rate': int((total_occupied / total_capacity * 100)) if total_capacity > 0 else 0,
            'icu_capacity': icu_capacity,
            'icu_occupied': icu_occupied,
        },
    })
    return render(request, "nurse/beds.html", context)


@nurse_required
def nurse_room_detail(request, room_id):
    """Nurse room detail view - shows active allotment for a room."""
    from rooms.models import Room, RoomAllotment, AllotmentStatus

    room = get_object_or_404(
        Room.objects.select_related('department'),
        id=room_id
    )

    # Get the active allotments for this room (a room may have several beds)
    active_allotments = RoomAllotment.objects.select_related(
        'room', 'room__department', 'patient', 'department',
        'attending_doctor', 'attending_doctor__user', 'created_by'
    ).filter(room=room, status=AllotmentStatus.ACTIVE).order_by('bed_number')
    allotment = active_allotments.first()

    # Occupancy history: chronological movement timeline (admissions, surgery
    # exits/returns, discharges) so a room's entries/exits are fully visible.
    from rooms.models import RoomMovement
    occupancy_movements = RoomMovement.objects.select_related(
        'patient', 'created_by'
    ).filter(room=room).order_by('-occurred_at', '-id')[:200]

    context = get_nurse_context(request)
    context.update({
        'title': 'Detalles de Asignacion',
        'active_nav': 'beds',
        'room': room,
        'allotment': allotment,
        'active_allotments': active_allotments,
        'occupancy_movements': occupancy_movements,
    })
    return render(request, "nurse/room_detail.html", context)


@nurse_required
def nurse_room_edit(request, room_id):
    """Nurse room edit view."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Editar Asignacion',
        'active_nav': 'beds',
        'room_id': room_id,
    })
    return render(request, "nurse/room_edit.html", context)


@nurse_required
def nurse_beds_new_allotment(request):
    """Nurse form to create new room allotment."""
    from rooms.models import Room, RoomStatus, RoomAllotment, AllotmentStatus
    from patients.models import Patient
    from emergencies.models import EmergencyVisit, EmergencyVisitStatus

    context = get_nurse_context(request)

    # Get available rooms (with available beds)
    rooms = Room.objects.select_related('department').filter(
        is_active=True,
        status__in=[RoomStatus.AVAILABLE, RoomStatus.RESERVED]
    ).order_by('floor', 'room_number')

    # Filter to only rooms with available beds
    rooms = [r for r in rooms if r.available_beds > 0]

    # Build per-room bed availability (which bed numbers are free)
    import json as _json
    room_beds = {}
    for r in rooms:
        occupied = set(
            RoomAllotment.objects.filter(
                room=r, status=AllotmentStatus.ACTIVE
            ).values_list('bed_number', flat=True)
        )
        occupied.discard(None)
        free_beds = [n for n in range(1, (r.capacity or 1) + 1) if n not in occupied]
        room_beds[r.id] = {'capacity': r.capacity, 'free': free_beds}
    room_beds_json = _json.dumps(room_beds)

    # Only show patients who:
    # 1. Have been referred from emergency (passed through admission)
    # 2. Don't already have an active room allotment
    patients_with_room = RoomAllotment.objects.filter(
        status=AllotmentStatus.ACTIVE
    ).values_list('patient_id', flat=True)

    referred_patients = EmergencyVisit.objects.filter(
        status=EmergencyVisitStatus.REFERRED,
        referral_department__isnull=False
    ).exclude(
        patient_id__in=patients_with_room
    ).values_list('patient_id', flat=True)

    patients = Patient.objects.filter(
        is_active=True,
        id__in=referred_patients
    ).order_by('first_name', 'last_name')

    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get doctors for attending_doctor selection
    from staff.models import MedicalStaff, StaffType
    doctors = MedicalStaff.objects.filter(
        staff_type=StaffType.DOCTOR,
        is_active=True
    ).select_related('user').order_by('user__first_name', 'user__last_name')

    context.update({
        'title': 'Nueva Asignacion',
        'active_nav': 'beds_new_allotment',
        'rooms': rooms,
        'room_beds_json': room_beds_json,
        'patients': patients,
        'departments': departments,
        'doctors': doctors,
    })
    return render(request, "nurse/beds_new_allotment.html", context)


@nurse_required
def nurse_allotment_detail(request, allotment_id):
    """Nurse view to see allotment details."""
    from rooms.models import RoomAllotment

    context = get_nurse_context(request)

    allotment = get_object_or_404(
        RoomAllotment.objects.select_related(
            'room', 'room__department', 'patient', 'department',
            'attending_doctor', 'attending_doctor__user', 'created_by'
        ),
        id=allotment_id
    )

    context.update({
        'title': 'Detalles de Asignación',
        'active_nav': 'beds',
        'allotment': allotment,
    })
    return render(request, "nurse/allotment_detail.html", context)


@nurse_required
def nurse_allotment_edit(request, allotment_id):
    """Nurse form to edit existing room allotment."""
    from rooms.models import Room, RoomAllotment, RoomStatus
    from patients.models import Patient
    from staff.models import MedicalStaff

    context = get_nurse_context(request)

    allotment = get_object_or_404(
        RoomAllotment.objects.select_related('room', 'patient', 'department', 'attending_doctor'),
        id=allotment_id
    )

    # Get all rooms (current room + available rooms)
    rooms = Room.objects.select_related('department').filter(
        is_active=True
    ).order_by('floor', 'room_number')

    # Filter: include current room or rooms with available beds
    rooms = [r for r in rooms if r.id == allotment.room_id or r.available_beds > 0]

    patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')
    from staff.models import StaffType
    doctors = MedicalStaff.objects.select_related('user').filter(
        staff_type=StaffType.DOCTOR,
        is_active=True
    ).order_by('user__first_name', 'user__last_name')
    departments = Department.objects.filter(is_active=True).order_by('name')

    context.update({
        'title': 'Editar Asignación',
        'active_nav': 'beds',
        'allotment': allotment,
        'rooms': rooms,
        'patients': patients,
        'doctors': doctors,
        'departments': departments,
    })
    return render(request, "nurse/beds_edit_allotment.html", context)


@nurse_required
def nurse_beds_add_room(request):
    """Nurse form to add new room."""
    from ui.models import GeneralSettings

    context = get_nurse_context(request)
    departments = Department.objects.filter(is_active=True).order_by('name')

    # Get number of floors from settings
    settings = GeneralSettings.objects.first()
    num_floors = settings.hospital_floors if settings else 5
    floors = list(range(1, num_floors + 1))

    context.update({
        'title': 'Nueva Habitacion',
        'active_nav': 'beds_add_room',
        'departments': departments,
        'floors': floors,
    })
    return render(request, "nurse/beds_add_room.html", context)


@nurse_required
def nurse_reports(request):
    """Nurse reports view."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Reportes',
        'active_nav': 'reports',
    })
    return render(request, "nurse/reports.html", context)


@nurse_required
def nurse_notifications(request):
    """Nurse notifications center view."""
    from ui.models import Notification
    context = get_nurse_context(request)
    context.update({
        'title': 'Notificaciones',
        'active_nav': 'notifications',
    })
    return render(request, "nurse/notifications/index.html", context)


# Reception-specific views (within nurse portal)
@nurse_required
def nurse_waiting_room(request):
    """Reception waiting room queue management view."""
    from ui.models import Caja, CajaAssignment, WaitingQueueTicket
    from staff.models import Doctor
    from django.utils import timezone

    today = timezone.now().date()
    context = get_nurse_context(request)

    # Get current user's active caja assignment
    current_assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).select_related('caja').first()

    current_caja = current_assignment.caja if current_assignment else None

    # Get waiting tickets for this caja
    waiting_tickets = []
    calling_ticket = None
    recently_attended = []
    waiting_count = 0
    attended_count = 0

    if current_caja:
        # Get tickets in waiting or calling status for this caja
        waiting_tickets = WaitingQueueTicket.objects.filter(
            caja=current_caja,
            date=today,
            status__in=['WAITING', 'CALLING']
        ).select_related('patient').order_by('arrived_at')

        # Find the one being called
        calling_ticket = waiting_tickets.filter(status='CALLING').first()

        # Get recently completed tickets
        recently_attended = WaitingQueueTicket.objects.filter(
            caja=current_caja,
            date=today,
            status='COMPLETED'
        ).select_related('patient', 'assigned_doctor').order_by('-completed_at')[:5]

        # Counts
        waiting_count = waiting_tickets.filter(status='WAITING').count()
        attended_count = WaitingQueueTicket.objects.filter(
            attended_by=request.user,
            date=today,
            status='COMPLETED'
        ).count()

    # Solo doctores en turno activo Y con consultorio asignado
    from departments.models import DepartmentRoom, RoomType, DepartmentStaffShift, StaffShiftStatus
    now = timezone.now()
    _today_code = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'][now.weekday()]
    _current_time = now.time()

    ids_explicit_shift = set(DepartmentStaffShift.objects.filter(
        starts_at__date__lte=today,
        ends_at__date__gte=today,
    ).exclude(status=StaffShiftStatus.CANCELLED).values_list('staff_id', flat=True))

    doctor_ids_with_room = list(DepartmentRoom.objects.filter(
        room_type=RoomType.CONSULT_ROOM,
        is_active=True,
        assigned_doctor__isnull=False,
    ).values_list('assigned_doctor_id', flat=True))

    def _doc_on_shift(doc):
        if doc.id in ids_explicit_shift:
            return True
        jp = doc.job_position
        if jp and jp.work_days and jp.shift_start_time and jp.shift_end_time:
            days = [d.strip() for d in jp.work_days.split(',') if d.strip()]
            if _today_code in days:
                st, et = jp.shift_start_time, jp.shift_end_time
                if et >= st:
                    return st <= _current_time <= et
                else:
                    return _current_time >= st or _current_time <= et
        return False

    doctors = [
        doc for doc in Doctor.objects.filter(
            is_active=True, id__in=doctor_ids_with_room
        ).select_related('user', 'job_position')
        if _doc_on_shift(doc)
    ]

    # Get all active cajas and their availability status
    all_cajas = Caja.objects.filter(is_active=True).order_by('number')

    # Get cajas currently assigned to other users today
    occupied_caja_ids = CajaAssignment.objects.filter(
        date=today,
        is_active=True
    ).exclude(user=request.user).values_list('caja_id', flat=True)

    # Build caja list with availability
    available_cajas = []
    for caja in all_cajas:
        is_occupied = caja.id in occupied_caja_ids
        is_current = current_caja and caja.id == current_caja.id
        available_cajas.append({
            'id': caja.id,
            'number': caja.number,
            'name': caja.name or f'Caja {caja.number}',
            'location': caja.location,
            'is_occupied': is_occupied,
            'is_current': is_current,
            'available': not is_occupied or is_current,
        })

    context.update({
        'title': 'Sala de Espera',
        'active_nav': 'waiting_room',
        'current_caja': current_caja,
        'current_assignment': current_assignment,
        'waiting_tickets': waiting_tickets,
        'calling_ticket': calling_ticket,
        'recently_attended': recently_attended,
        'waiting_count': waiting_count,
        'attended_count': attended_count,
        'doctors': doctors,
        'available_cajas': available_cajas,
    })
    return render(request, "nurse/waiting_room.html", context)


@nurse_required
def nurse_patient_register(request):
    """Reception patient registration view."""
    context = get_nurse_context(request)

    # Get pre-fill data from query params (from waiting room)
    cedula = request.GET.get('cedula', '')
    ticket_id = request.GET.get('ticket_id', '')

    context.update({
        'title': 'Registro de Pacientes',
        'active_nav': 'patient_register',
        'prefill_cedula': cedula,
        'prefill_ticket_id': ticket_id,
    })
    return render(request, "nurse/patient_register.html", context)


@nurse_required
def nurse_admission(request):
    """Reception patient admission view."""
    from rooms.models import Room, RoomAllotment, RoomStatus, AllotmentStatus
    from django.utils import timezone
    from django.db.models import Count, Q

    today = timezone.now().date()

    # Get active admissions (current patients)
    active_admissions = RoomAllotment.objects.filter(
        status=AllotmentStatus.ACTIVE
    ).select_related('patient', 'room', 'attending_doctor__user', 'department').order_by('-allotment_date')[:20]

    # Get today's admissions
    today_admissions = RoomAllotment.objects.filter(
        allotment_date__date=today
    ).select_related('patient', 'room', 'attending_doctor__user').order_by('-allotment_date')

    # Get today's discharges
    today_discharges = RoomAllotment.objects.filter(
        actual_discharge__date=today,
        status=AllotmentStatus.DISCHARGED
    ).count()

    # Room stats by department
    room_stats_qs = Room.objects.filter(is_active=True).values(
        'department__name'
    ).annotate(
        total=Count('id'),
        available=Count('id', filter=Q(status=RoomStatus.AVAILABLE)),
        occupied=Count('id', filter=Q(status=RoomStatus.OCCUPIED))
    )

    # Build room_stats dict for template
    all_rooms = Room.objects.filter(is_active=True)
    total_beds = sum(r.capacity for r in all_rooms)
    occupied_beds = sum(r.occupied_beds for r in all_rooms)
    available_beds = total_beds - occupied_beds

    by_department = {}
    for stat in room_stats_qs:
        dept_name = stat['department__name'] or 'General'
        by_department[dept_name] = {
            'total': stat['total'],
            'available': stat['available'],
            'occupied': stat['occupied'],
        }

    # Stats by floor
    by_floor = all_rooms.values('floor').annotate(
        total=Count('id'),
        occupied=Count('id', filter=Q(status=RoomStatus.OCCUPIED))
    ).order_by('floor')

    # Stats by room type
    by_type = all_rooms.values('room_type').annotate(
        total=Count('id'),
        occupied=Count('id', filter=Q(status=RoomStatus.OCCUPIED))
    ).order_by('room_type')

    # Format by_type for display
    by_type_formatted = []
    for rt in by_type:
        room_type_display = dict(Room._meta.get_field('room_type').choices).get(rt['room_type'], rt['room_type'])
        by_type_formatted.append({
            'type': room_type_display,
            'total': rt['total'],
            'occupied': rt['occupied'],
        })

    room_stats = {
        'total_beds': total_beds,
        'occupied_beds': occupied_beds,
        'available_beds': available_beds,
        'occupancy_rate': (occupied_beds / total_beds * 100) if total_beds > 0 else 0,
        'by_department': by_department,
        'by_floor': by_floor,
        'by_type': by_type_formatted,
    }

    # Available rooms for selection
    available_rooms = Room.objects.filter(
        is_active=True,
        status=RoomStatus.AVAILABLE
    ).select_related('department').order_by('department__name', 'room_number')

    # Get doctors for assignment
    from staff.models import MedicalStaff
    doctors = MedicalStaff.objects.filter(
        user__is_active=True,
        is_active=True
    ).select_related('user')[:50]

    # Get emergency patients referred for hospitalization (pending admission)
    from emergencies.models import EmergencyVisit, EmergencyVisitStatus
    referred_visits = EmergencyVisit.objects.filter(
        status=EmergencyVisitStatus.REFERRED,
        referral_department__isnull=False
    ).select_related(
        'patient', 'department', 'referral_department', 'attending_doctor__user'
    ).order_by('-closed_at')[:50]

    # A referred patient is no longer "pending admission" once they have been
    # admitted (any RoomAllotment created on/after the referral) - even if they
    # were later discharged. Otherwise discharged patients reappear as pending.
    pending_hospitalization = []
    for visit in referred_visits:
        ref_time = visit.closed_at or visit.arrival_at
        already_admitted = RoomAllotment.objects.filter(
            patient_id=visit.patient_id,
            allotment_date__gte=ref_time
        ).exists()
        if not already_admitted:
            pending_hospitalization.append(visit)
        if len(pending_hospitalization) >= 20:
            break

    context = get_nurse_context(request)
    context.update({
        'title': 'Admisión Hospitalaria',
        'active_nav': 'admission',
        'active_admissions': active_admissions,
        'today_admissions': today_admissions,
        'today_admissions_count': today_admissions.count(),
        'today_discharges_count': today_discharges,
        'active_count': active_admissions.count(),
        'room_stats': room_stats,
        'available_rooms': available_rooms,
        'doctors': doctors,
        'pending_hospitalization': pending_hospitalization,
    })
    return render(request, "nurse/admission.html", context)


@nurse_required
def nurse_emergencias(request):
    """Nurse view for emergencies - filtered by nurse's department."""
    from emergencies.models import EmergencyVisit, EmergencyVisitStatus
    from departments.models import DepartmentUnit
    from staff.models import MedicalStaff, StaffType
    from django.db.models import Q

    context = get_nurse_context(request)
    nurse = context.get('nurse')
    department = None
    if nurse and nurse.job_position:
        department = nurse.job_position.department

    # Filter visits by nurse's department
    if department:
        visits = EmergencyVisit.objects.filter(
            department=department
        ).exclude(
            status__in=[EmergencyVisitStatus.DISCHARGED, EmergencyVisitStatus.REFERRED]
        ).select_related(
            'patient', 'department', 'unit', 'attending_doctor', 'attending_doctor__user'
        ).order_by('-arrival_at')

        # Get available units in the department
        units = DepartmentUnit.objects.filter(
            department=department,
            is_active=True
        ).order_by('name')

        # Get available doctors in the department
        available_doctors = MedicalStaff.objects.filter(
            Q(job_position__department=department) | Q(job_position__unit__department=department),
            staff_type=StaffType.DOCTOR,
            is_active=True
        ).select_related('user', 'job_position', 'job_position__unit').distinct()
    else:
        # If no department assigned, show nothing
        visits = EmergencyVisit.objects.none()
        units = DepartmentUnit.objects.none()
        available_doctors = MedicalStaff.objects.none()

    # Stats by status
    stats = {
        'registered': visits.filter(status=EmergencyVisitStatus.REGISTERED).count(),
        'waiting': visits.filter(status=EmergencyVisitStatus.WAITING).count(),
        'in_consultation': visits.filter(status=EmergencyVisitStatus.IN_CONSULTATION).count(),
        'pending_pharmacy': visits.filter(status=EmergencyVisitStatus.PENDING_PHARMACY).count(),
        'total': visits.count(),
    }

    context.update({
        'active_nav': 'emergencias',
        'title': 'Emergencias',
        'visits': visits,
        'stats': stats,
        'department': department,
        'statuses': EmergencyVisitStatus.choices,
        'units': units,
        'available_doctors': available_doctors,
    })
    return render(request, "nurse/emergencias.html", context)


@nurse_required
def nurse_billing(request):
    """Reception billing and invoicing view."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Facturación',
        'active_nav': 'billing',
    })
    return render(request, "nurse/billing.html", context)


@nurse_required
def nurse_invoices(request):
    """Reception invoices management view (same layout as admin)."""
    from billing.models import Invoice, InvoiceStatus
    context = get_nurse_context(request)

    # Filters
    status_filter = request.GET.get("status", "")
    department_filter = request.GET.get("department", "")
    search = request.GET.get("q", "")
    date_from = request.GET.get("date_from", "")
    date_to = request.GET.get("date_to", "")

    invoices = Invoice.objects.select_related("patient", "department").order_by("-created_at")
    if status_filter:
        invoices = invoices.filter(status=status_filter)
    if department_filter:
        invoices = invoices.filter(department_id=department_filter)
    if search:
        invoices = invoices.filter(
            Q(invoice_number__icontains=search) |
            Q(patient__first_name__icontains=search) |
            Q(patient__last_name__icontains=search)
        )
    if date_from:
        invoices = invoices.filter(created_at__date__gte=date_from)
    if date_to:
        invoices = invoices.filter(created_at__date__lte=date_to)

    counts = {
        "total": Invoice.objects.count(),
        "paid": Invoice.objects.filter(status=InvoiceStatus.PAID).count(),
        "issued": Invoice.objects.filter(status=InvoiceStatus.ISSUED).count(),
        "draft": Invoice.objects.filter(status=InvoiceStatus.DRAFT).count(),
    }

    page = int(request.GET.get("page", 1))
    per_page = 20
    total_count = invoices.count()
    invoices = invoices[(page - 1) * per_page:page * per_page]

    departments = Department.objects.filter(is_active=True).order_by("name")

    context.update({
        'title': 'Facturas',
        'active_nav': 'invoices',
        'invoices': invoices,
        'counts': counts,
        'departments': departments,
        'total_count': total_count,
        'current_page': page,
        'has_previous': page > 1,
        'has_next': page * per_page < total_count,
    })
    return render(request, "nurse/invoices.html", context)


@nurse_required
def nurse_charges(request):
    """Reception charges management view (same layout as admin)."""
    from billing.models import Charge, Invoice, InvoiceStatus
    from ui.models import ServiceCharge, MedicalExam, PharmacyProduct
    from patients.models import Patient
    from django.db.models import Sum
    from datetime import date

    context = get_nurse_context(request)

    charges_qs = Charge.objects.select_related(
        'invoice', 'service', 'exam', 'pharmacy_product', 'patient', 'created_by'
    ).order_by('-created_at')

    # Filters
    status_filter = request.GET.get('status', '')
    patient_filter = request.GET.get('patient', '')
    charge_type_filter = request.GET.get('type', '')
    search = request.GET.get('q', '')

    if status_filter:
        charges_qs = charges_qs.filter(invoice__status=status_filter)
    if patient_filter:
        charges_qs = charges_qs.filter(patient_id=patient_filter)
    if charge_type_filter:
        charges_qs = charges_qs.filter(charge_type=charge_type_filter)
    if search:
        charges_qs = charges_qs.filter(
            Q(service__name__icontains=search) |
            Q(exam__name__icontains=search) |
            Q(pharmacy_product__name__icontains=search) |
            Q(patient__first_name__icontains=search) |
            Q(patient__last_name__icontains=search) |
            Q(invoice__invoice_number__icontains=search) |
            Q(description__icontains=search)
        )

    today = date.today()
    counts = {
        'total': Charge.objects.count(),
        'today': Charge.objects.filter(created_at__date=today).count(),
        'open_invoices': Invoice.objects.filter(status=InvoiceStatus.DRAFT).count(),
        'today_amount': Charge.objects.filter(created_at__date=today).aggregate(
            total=Sum('subtotal'))['total'] or 0,
    }

    context.update({
        'title': 'Cobros',
        'active_nav': 'charges',
        'charges': charges_qs[:100],
        'counts': counts,
        'services': ServiceCharge.objects.filter(is_active=True).order_by('category', 'name'),
        'exams': MedicalExam.objects.filter(is_active=True).order_by('category', 'name'),
        'pharmacy_products': PharmacyProduct.objects.filter(is_active=True).order_by('category', 'name'),
        'patients': Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')[:100],
    })
    return render(request, "nurse/charges.html", context)


@nurse_required
def nurse_calendario(request):
    """Reception calendar view with department appointments."""
    import json as _json
    from staff.models import Doctor
    from appointments.models import Appointment
    from datetime import timedelta
    from django.utils import timezone

    context = get_nurse_context(request)
    nurse = context.get('nurse')

    today = timezone.now().date()
    start_date = today - timedelta(days=30)
    end_date = today + timedelta(days=60)

    # Filter appointments by nurse department if available
    appt_qs = Appointment.objects.filter(
        start_at__date__gte=start_date,
        start_at__date__lte=end_date,
    ).select_related('patient', 'doctor__user', 'doctor__job_position__department')

    if nurse and hasattr(nurse, 'job_position') and nurse.job_position and nurse.job_position.department:
        appt_qs = appt_qs.filter(doctor__job_position__department=nurse.job_position.department)

    STATUS_COLORS = {
        'PENDING': '#f59e0b', 'CONFIRMED': '#2563eb', 'ATTENDED': '#10b981',
        'COMPLETED': '#10b981', 'CANCELLED': '#ef4444', 'NO_SHOW': '#6b7280',
        'LATE': '#f59e0b',
    }

    auto_events = []
    for apt in appt_qs[:200]:
        end_dt = apt.end_at if apt.end_at else (apt.start_at + timedelta(minutes=30))
        auto_events.append({
            'id': f'appt-{apt.id}',
            'title': f'{apt.patient.first_name} {apt.patient.last_name}',
            'date': apt.start_at.date().isoformat(),
            'start_time': apt.start_at.strftime('%H:%M'),
            'end_time': end_dt.strftime('%H:%M'),
            'location': f'Dr. {apt.doctor.user.last_name}' if apt.doctor else '',
            'description': apt.reason or apt.appointment_type or 'Consulta',
            'color': STATUS_COLORS.get(apt.status, '#2563eb'),
            'category': 'appointment',
            'category_display': 'Cita',
        })

    # Department staff work schedules (recurring shifts) -> category 'schedule'
    if nurse and hasattr(nurse, 'job_position') and nurse.job_position and nurse.job_position.department:
        from staff.models import MedicalStaff
        dept = nurse.job_position.department
        staff_with_shifts = MedicalStaff.objects.filter(
            job_position__department=dept,
            is_active=True,
            job_position__shift_start_time__isnull=False,
            job_position__shift_end_time__isnull=False,
        ).select_related('user', 'job_position')

        day_codes = {0: 'MON', 1: 'TUE', 2: 'WED', 3: 'THU', 4: 'FRI', 5: 'SAT', 6: 'SUN'}
        sched_start = today
        sched_end = today + timedelta(days=30)
        cur = sched_start
        while cur <= sched_end:
            dc = day_codes[cur.weekday()]
            for staff in staff_with_shifts:
                jp = staff.job_position
                wd = (jp.work_days or '').upper()
                if not wd or dc not in wd:
                    continue
                if staff.user:
                    name = staff.user.get_full_name() or staff.user.username
                else:
                    name = f"{staff.first_name} {staff.last_name}".strip()
                auto_events.append({
                    'id': f'sched-{staff.id}-{cur.isoformat()}',
                    'title': name,
                    'date': cur.isoformat(),
                    'start_time': jp.shift_start_time.strftime('%H:%M'),
                    'end_time': jp.shift_end_time.strftime('%H:%M'),
                    'location': jp.title,
                    'description': f'Turno - {jp.title}',
                    'color': '#8b5cf6',
                    'category': 'schedule',
                    'category_display': 'Horario',
                })
            cur += timedelta(days=1)

    context.update({
        'title': 'Calendario',
        'active_nav': 'calendario',
        'doctors': Doctor.objects.filter(is_active=True),
        'appt_events_json': _json.dumps(auto_events),
    })
    return render(request, "nurse/calendario.html", context)


@nurse_required
def nurse_chat(request):
    """Nurse chat view for team communication."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Chat',
        'active_nav': 'chat',
    })
    return render(request, "nurse/chat.html", context)


@nurse_required
def nurse_email(request):
    """Nurse email view for formal communications."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Correo',
        'active_nav': 'email',
    })
    return render(request, "nurse/email.html", context)


@nurse_required
def nurse_reviews(request):
    """Nurse reviews and ratings view."""
    from ui.models import NurseReview, ReviewStatus
    from django.db.models import Avg, Count, Q
    from django.utils import timezone

    context = get_nurse_context(request)
    nurse = context.get('nurse')

    # Get nurse's department
    nurse_department = None
    if nurse and hasattr(nurse, 'job_position') and nurse.job_position:
        nurse_department = nurse.job_position.department

    # Reviews for the nurse's profile (where they are the staff being reviewed)
    profile_reviews = []
    profile_stats = {
        'avg_rating': 0,
        'total_reviews': 0,
        'five_star': 0,
        'four_star': 0,
        'three_star': 0,
        'two_star': 0,
        'one_star': 0,
        'this_month': 0,
        'recommendation_rate': 0,
    }

    if nurse:
        profile_reviews_qs = NurseReview.objects.filter(
            nurse=nurse
        ).select_related('patient').order_by('-created_at')

        profile_reviews = list(profile_reviews_qs[:20])

        # Calculate profile stats
        stats_data = profile_reviews_qs.aggregate(
            avg_rating=Avg('rating'),
            total_reviews=Count('id'),
            five_star=Count('id', filter=Q(rating=5)),
            four_star=Count('id', filter=Q(rating=4)),
            three_star=Count('id', filter=Q(rating=3)),
            two_star=Count('id', filter=Q(rating=2)),
            one_star=Count('id', filter=Q(rating=1)),
        )

        # This month reviews
        month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        this_month_count = profile_reviews_qs.filter(created_at__gte=month_start).count()

        # Recommendation rate (ratings >= 4)
        total = stats_data['total_reviews'] or 0
        good_reviews = (stats_data['five_star'] or 0) + (stats_data['four_star'] or 0)
        recommendation_rate = int((good_reviews / total * 100)) if total > 0 else 0

        profile_stats = {
            'avg_rating': round(stats_data['avg_rating'] or 0, 1),
            'total_reviews': total,
            'five_star': stats_data['five_star'] or 0,
            'four_star': stats_data['four_star'] or 0,
            'three_star': stats_data['three_star'] or 0,
            'two_star': stats_data['two_star'] or 0,
            'one_star': stats_data['one_star'] or 0,
            'this_month': this_month_count,
            'recommendation_rate': recommendation_rate,
        }

    # Reviews for the department
    dept_reviews = []
    dept_stats = {
        'avg_rating': 0,
        'total_reviews': 0,
        'five_star': 0,
        'four_star': 0,
        'three_star': 0,
        'two_star': 0,
        'one_star': 0,
        'this_month': 0,
        'satisfaction_rate': 0,
    }

    if nurse_department:
        dept_reviews_qs = NurseReview.objects.filter(
            nurse__job_position__department=nurse_department
        ).select_related('nurse__user', 'patient').order_by('-created_at')

        dept_reviews = list(dept_reviews_qs[:20])

        # Calculate department stats
        dept_data = dept_reviews_qs.aggregate(
            avg_rating=Avg('rating'),
            total_reviews=Count('id'),
            five_star=Count('id', filter=Q(rating=5)),
            four_star=Count('id', filter=Q(rating=4)),
            three_star=Count('id', filter=Q(rating=3)),
            two_star=Count('id', filter=Q(rating=2)),
            one_star=Count('id', filter=Q(rating=1)),
        )

        # This month
        month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        dept_this_month = dept_reviews_qs.filter(created_at__gte=month_start).count()

        # Satisfaction rate
        dept_total = dept_data['total_reviews'] or 0
        dept_good = (dept_data['five_star'] or 0) + (dept_data['four_star'] or 0)
        satisfaction_rate = int((dept_good / dept_total * 100)) if dept_total > 0 else 0

        dept_stats = {
            'avg_rating': round(dept_data['avg_rating'] or 0, 1),
            'total_reviews': dept_total,
            'five_star': dept_data['five_star'] or 0,
            'four_star': dept_data['four_star'] or 0,
            'three_star': dept_data['three_star'] or 0,
            'two_star': dept_data['two_star'] or 0,
            'one_star': dept_data['one_star'] or 0,
            'this_month': dept_this_month,
            'satisfaction_rate': satisfaction_rate,
        }

    context.update({
        'title': 'Reseñas',
        'active_nav': 'reviews',
        'profile_reviews': profile_reviews,
        'profile_stats': profile_stats,
        'dept_reviews': dept_reviews,
        'dept_stats': dept_stats,
        'nurse_department': nurse_department,
    })
    return render(request, "nurse/reviews.html", context)


@nurse_required
def nurse_surveys(request):
    """Nurse surveys and feedback view."""
    from ui.models import Survey, SurveyStatus, SurveyResponse
    from django.db.models import Count, Avg, Q
    from django.utils import timezone
    from datetime import timedelta

    context = get_nurse_context(request)
    nurse = context.get('nurse')

    # Get nurse's department
    nurse_department = None
    if nurse and hasattr(nurse, 'job_position') and nurse.job_position:
        nurse_department = nurse.job_position.department

    # Get surveys for this department or global surveys (department=null)
    if nurse_department:
        surveys_qs = Survey.objects.filter(
            is_active=True
        ).filter(
            Q(department=nurse_department) | Q(department__isnull=True)
        ).order_by('-created_at')
    else:
        # If no department, only show global surveys
        surveys_qs = Survey.objects.filter(is_active=True, department__isnull=True).order_by('-created_at')

    # Calculate stats
    active_surveys_count = surveys_qs.filter(status=SurveyStatus.ACTIVE).count()

    # Get responses from this month
    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly_responses = SurveyResponse.objects.filter(created_at__gte=month_start).count()

    # Average rating and completion
    all_responses = SurveyResponse.objects.all()
    avg_stats = all_responses.aggregate(avg_rating=Avg('rating'))
    avg_rating = round(avg_stats['avg_rating'], 1) if avg_stats['avg_rating'] else None

    # Build survey data with stats
    surveys = []
    total_completion = 0
    for survey in surveys_qs[:10]:
        responses_count = SurveyResponse.objects.filter(survey=survey).count()
        progress_percent = min(100, int((responses_count / survey.target_responses) * 100)) if survey.target_responses > 0 else 0
        questions_count = survey.questions.count() if hasattr(survey, 'questions') else 0

        # Get average score for this survey
        survey_avg = SurveyResponse.objects.filter(survey=survey).aggregate(avg=Avg('rating'))
        average_score = round(survey_avg['avg'], 1) if survey_avg['avg'] else None

        surveys.append({
            'id': survey.id,
            'title': survey.title,
            'description': survey.description,
            'status': 'active' if survey.status == SurveyStatus.ACTIVE else ('completed' if survey.status == SurveyStatus.CLOSED else 'pending'),
            'responses_count': responses_count,
            'target_responses': survey.target_responses,
            'progress_percent': progress_percent,
            'questions_count': questions_count,
            'average_score': average_score,
            'positive_percent': None,
        })
        total_completion += progress_percent

    avg_completion = int(total_completion / len(surveys)) if surveys else 0

    # Get recent responses
    recent_responses = SurveyResponse.objects.select_related('survey').order_by('-created_at')[:10]

    context.update({
        'title': 'Encuestas',
        'active_nav': 'surveys',
        'surveys': surveys,
        'active_surveys_count': active_surveys_count,
        'monthly_responses': monthly_responses,
        'avg_rating': avg_rating,
        'avg_completion': avg_completion,
        'recent_responses': recent_responses,
    })
    return render(request, "nurse/surveys.html", context)


@nurse_required
def nurse_survey_create(request):
    """Nurse survey create page."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Crear Encuesta',
        'active_nav': 'surveys',
    })
    return render(request, "nurse/feedback/survey_create.html", context)


@nurse_required
def nurse_survey_detail(request, survey_id):
    """Nurse survey detail page."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Detalles de Encuesta',
        'active_nav': 'surveys',
        'survey_id': survey_id,
    })
    return render(request, "nurse/feedback/survey_detail.html", context)


@nurse_required
def nurse_survey_edit(request, survey_id):
    """Nurse survey edit page."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Editar Encuesta',
        'active_nav': 'surveys',
        'survey_id': survey_id,
    })
    return render(request, "nurse/feedback/survey_edit.html", context)


@nurse_required
def nurse_survey_responses(request, survey_id):
    """Nurse survey responses detail page."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Respuestas de Encuesta',
        'active_nav': 'surveys',
        'survey_id': survey_id,
    })
    return render(request, "nurse/feedback/survey_responses.html", context)


@nurse_required
def nurse_patient_history(request):
    """Reception patient history basic view."""
    context = get_nurse_context(request)
    context.update({
        'title': 'Historial de Pacientes',
        'active_nav': 'patient_history',
    })
    return render(request, "nurse/patient_history.html", context)


@nurse_required
def nurse_caja_select(request):
    """Reception caja/window selection view."""
    from ui.models import Caja, CajaAssignment, WaitingQueueTicket
    from django.utils import timezone

    today = timezone.now().date()
    context = get_nurse_context(request)

    # Check if user already has an active assignment
    current_assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).select_related('caja').first()

    # Get all active cajas with their current assignments
    cajas = Caja.objects.filter(is_active=True).order_by('number')
    cajas_data = []

    for caja in cajas:
        # Get today's active assignment for this caja
        assignment = CajaAssignment.objects.filter(
            caja=caja,
            date=today,
            is_active=True
        ).select_related('user').first()

        # Count waiting tickets
        waiting_count = WaitingQueueTicket.objects.filter(
            caja=caja,
            date=today,
            status__in=['WAITING', 'CALLING']
        ).count()

        # Count completed tickets today
        attended_count = WaitingQueueTicket.objects.filter(
            caja=caja,
            date=today,
            status='COMPLETED'
        ).count()

        cajas_data.append({
            'caja': caja,
            'assignment': assignment,
            'is_occupied': assignment is not None,
            'is_mine': assignment and assignment.user == request.user,
            'waiting_count': waiting_count,
            'attended_count': attended_count,
        })

    context.update({
        'title': 'Seleccionar Caja',
        'active_nav': 'caja_select',
        'is_reception': True,
        'cajas_data': cajas_data,
        'current_assignment': current_assignment,
    })
    return render(request, "nurse/caja_select.html", context)


# ============================================================================
# TECHNICIAN PORTAL VIEWS
# ============================================================================

def technician_required(view_func):
    """Decorator que requiere que el usuario tenga rol de tecnologo."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("/")
        from users.models import UserRole
        if not request.user.has_any_role(UserRole.TECHNICIAN, UserRole.PHARMACIST):
            messages.error(request, "No tienes permiso para acceder al portal de tecnologo.")
            return redirect("/")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def get_tech_context(request):
    """Get common context for technician portal."""
    from ui.models import GeneralSettings
    from staff.models import MedicalStaff

    # Check if technician handles pharmacy, lab, imaging based on specialization
    is_pharmacy = False
    is_lab = False
    is_imaging = False
    can_validate_lab = False
    can_validate_imaging = False
    staff = None

    try:
        staff = request.user.staff_profile
        # Check job_title, specialty, job_position title/specialty, and department for keywords
        search_parts = [
            str(staff.job_title or ''),
            str(staff.specialty or ''),
        ]

        # Add job_position fields if exists
        if staff.job_position:
            search_parts.append(str(staff.job_position.title or ''))
            search_parts.append(str(staff.job_position.specialty or ''))
            # Add department name if exists
            if staff.job_position.department:
                search_parts.append(str(staff.job_position.department.name or ''))

        search_text = ' '.join(search_parts).lower()

        # Detect pharmacy specialization
        if any(word in search_text for word in ['farmacia', 'pharmacy', 'farmaceutic', 'pharmacist', 'drogueria']):
            is_pharmacy = True

        # Detect lab specialization
        if any(word in search_text for word in [
            'laboratorio', 'laboratory', 'lab', 'bacterio', 'microbio',
            'hematolog', 'quimica clinica', 'parasitolog', 'bioquimica'
        ]):
            is_lab = True

        # Detect imaging specialization
        if any(word in search_text for word in [
            'imagen', 'imaging', 'radiolog', 'rayos', 'xray', 'x-ray',
            'ultrasonido', 'ecograf', 'tomograf', 'resonancia', 'tac',
            'rm', 'usg', 'mamograf'
        ]):
            is_imaging = True

        # Get validation permissions from staff profile
        can_validate_lab = getattr(staff, 'can_validate_lab', False)
        can_validate_imaging = getattr(staff, 'can_validate_imaging', False)

        # Si no tiene especialización definida, no ve ninguna sección especializada
        # Debe tener una especialización para acceder a las secciones

    except MedicalStaff.DoesNotExist:
        # Sin perfil de staff, no ve nada especializado
        pass

    # Get department from job_position if available
    tech_department = None
    if staff and staff.job_position and staff.job_position.department:
        tech_department = staff.job_position.department

    context = {
        'user': request.user,
        'staff': staff,
        'tech_staff': staff,  # Alias for templates
        'tech_department': tech_department,
        'is_pharmacy': is_pharmacy,
        'is_lab': is_lab,
        'is_imaging': is_imaging,
        'can_validate_lab': can_validate_lab,
        'can_validate_imaging': can_validate_imaging,
    }

    try:
        context['hospital_settings'] = GeneralSettings.load()
    except Exception:
        pass

    return context


def tech_login(request):
    """Technician login view."""
    from ui.models import GeneralSettings

    if request.user.is_authenticated:
        from users.models import UserRole
        if request.user.has_any_role(UserRole.TECHNICIAN, UserRole.PHARMACIST):
            return redirect("tech-dashboard")
        return redirect("/")

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=email, password=password)

        if user is not None:
            from users.models import UserRole
            if user.has_any_role(UserRole.TECHNICIAN, UserRole.PHARMACIST):
                login(request, user)
                return redirect("tech-dashboard")
            else:
                messages.error(request, "Esta cuenta no tiene acceso al portal de tecnologo.")
        else:
            messages.error(request, "Credenciales invalidas.")

    context = {}
    try:
        context['hospital_settings'] = GeneralSettings.load()
    except Exception:
        pass

    return render(request, "technician/login.html", context)


def tech_logout(request):
    """Technician logout view."""
    logout(request)
    return redirect("/")


@technician_required
def tech_dashboard(request):
    """Redirect technician to their main page based on type."""
    context = get_tech_context(request)

    # Redirigir a la página principal según el tipo de tecnólogo
    if context.get('is_pharmacy'):
        return redirect('tech-pharmacy')
    elif context.get('is_imaging'):
        return redirect('tech-imaging-orders')
    elif context.get('is_lab'):
        return redirect('tech-lab-orders')
    else:
        # Si no tiene tipo definido, ir a farmacia por defecto
        return redirect('tech-pharmacy')


@technician_required
def tech_pharmacy(request):
    """Technician pharmacy point of sale view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Punto de Venta',
        'active_nav': 'pharmacy',
        'page_title': 'Punto de Venta',
    })

    from ui.models import PharmacyProduct, MedicationCategory
    from patients.models import Patient
    from billing.models import Insurer

    # Show ALL products (including out of stock) - out of stock are visually disabled in template
    products = PharmacyProduct.objects.filter(is_active=True).order_by('name')
    patients = Patient.objects.filter(is_active=True).order_by('first_name', 'last_name')[:100]
    insurers = Insurer.objects.filter(is_active=True).order_by('name')

    context['products'] = products
    context['patients'] = patients
    context['categories'] = MedicationCategory.choices
    context['insurers'] = insurers

    return render(request, "technician/pharmacy.html", context)


@technician_required
def tech_inventory(request):
    """Technician pharmacy inventory view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Inventario',
        'active_nav': 'inventory',
    })

    from ui.models import PharmacyProduct, MedicationCategory

    products = PharmacyProduct.objects.filter(is_active=True).order_by('category', 'name')

    context['products'] = products
    context['total_products'] = products.count()
    context['expired_count'] = sum(1 for p in products if p.is_expired)
    context['expiring_count'] = sum(1 for p in products if p.is_expiring_soon)
    context['low_stock_count'] = sum(1 for p in products if p.is_low_stock and p.stock > 0)
    context['out_of_stock_count'] = products.filter(stock=0).count()
    context['categories'] = MedicationCategory.choices

    return render(request, "technician/inventory.html", context)


@technician_required
def tech_prescriptions(request):
    """Technician prescriptions view - shows all sales (with and without prescription)."""
    context = get_tech_context(request)
    context.update({
        'title': 'Ventas del Dia',
        'active_nav': 'prescriptions',
    })

    from ui.models import Prescription, PharmacyTicket, PharmacyTicketStatus, PharmacySale
    from django.db.models import Case, When, Value, IntegerField

    today = timezone.now().date()

    # Get pharmacy tickets that are waiting, being attended (active queue)
    active_tickets = PharmacyTicket.objects.filter(
        date=today,
        status__in=[PharmacyTicketStatus.WAITING, PharmacyTicketStatus.CALLING, PharmacyTicketStatus.ATTENDING]
    ).select_related('patient', 'prescription', 'prescription__doctor').prefetch_related(
        'prescription__medications'
    ).annotate(
        status_order=Case(
            When(status=PharmacyTicketStatus.ATTENDING, then=Value(1)),
            When(status=PharmacyTicketStatus.CALLING, then=Value(2)),
            When(status=PharmacyTicketStatus.WAITING, then=Value(3)),
            default=Value(5),
            output_field=IntegerField()
        )
    ).order_by('status_order', 'checked_in_at')

    # Get ALL sales from today (both with ticket/prescription and without)
    all_sales = PharmacySale.objects.filter(
        created_at__date=today
    ).select_related('patient', 'ticket', 'ticket__prescription', 'ticket__prescription__doctor', 'created_by').prefetch_related(
        'items', 'items__product'
    ).order_by('-created_at')

    context['active_tickets'] = active_tickets
    context['all_sales'] = all_sales
    context['waiting_count'] = active_tickets.filter(status=PharmacyTicketStatus.WAITING).count()
    context['attending_count'] = active_tickets.filter(status=PharmacyTicketStatus.ATTENDING).count()
    context['sales_with_prescription'] = all_sales.filter(ticket__isnull=False).count()
    context['sales_without_prescription'] = all_sales.filter(ticket__isnull=True).count()
    context['total_sales_today'] = all_sales.count()

    return render(request, "technician/prescriptions.html", context)


@technician_required
def tech_pharmacy_waiting_room(request):
    """Pharmacy waiting room - check-in patients with prescription code."""
    from ui.models import PharmacyTicket, PharmacyTicketStatus, TechnicianAreaAssignment, TechnicianAreaType
    from departments.models import DepartmentRoom

    context = get_tech_context(request)
    context.update({
        'title': 'Sala de Espera - Farmacia',
        'active_nav': 'pharmacy_waiting',
    })

    today = timezone.now().date()

    # Check for active area assignment
    current_assignment = TechnicianAreaAssignment.get_active_assignment(
        request.user, TechnicianAreaType.PHARMACY
    )
    context['current_assignment'] = current_assignment

    # Get available pharmacy areas for assignment
    available_rooms = DepartmentRoom.objects.filter(
        room_type='PHARMACY',
        is_active=True
    ).order_by('name')
    context['available_rooms'] = available_rooms

    # Base queryset for today
    today_tickets = PharmacyTicket.objects.filter(date=today)

    # Get counts first (before slicing)
    context['waiting_count'] = today_tickets.filter(status=PharmacyTicketStatus.WAITING).count()
    context['attending_count'] = today_tickets.filter(status=PharmacyTicketStatus.ATTENDING).count()
    context['dispensed_count'] = today_tickets.filter(status=PharmacyTicketStatus.DISPENSED).count()

    # Get today's pharmacy queue (with slice)
    queue = today_tickets.select_related(
        'patient', 'prescription', 'attended_by', 'assigned_room'
    ).order_by('-checked_in_at')[:50]

    context['queue'] = queue
    context['area_type'] = 'PHARMACY'

    return render(request, "technician/pharmacy_waiting_room.html", context)


@technician_required
def tech_pharmacy_checkin(request):
    """API endpoint to check-in a patient with prescription code."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    import json
    from ui.models import Prescription, PharmacyTicket, PharmacyTicketStatus
    from patients.models import Patient

    try:
        data = json.loads(request.body)
        cedula = data.get('cedula', '').strip()
        prescription_code = data.get('prescription_code', '').strip()

        if not cedula:
            return JsonResponse({'success': False, 'error': 'La cedula es requerida'})

        if not prescription_code:
            return JsonResponse({'success': False, 'error': 'El codigo de receta es requerido'})

        # Find patient by cedula
        patient = Patient.objects.filter(identity_document=cedula).first()
        if not patient:
            return JsonResponse({'success': False, 'error': 'Paciente no encontrado con esa cedula'})

        # Find prescription by code
        prescription = Prescription.objects.filter(
            prescription_number=prescription_code,
            patient=patient,
            is_active=True
        ).first()

        if not prescription:
            # Check if prescription exists but is inactive (already used)
            inactive_prescription = Prescription.objects.filter(
                prescription_number=prescription_code,
                patient=patient,
                is_active=False
            ).first()
            if inactive_prescription:
                return JsonResponse({
                    'success': False,
                    'error': f'Receta {prescription_code} ya fue despachada'
                })
            # Check if there's a dispensed ticket
            dispensed_ticket = PharmacyTicket.objects.filter(
                prescription__prescription_number=prescription_code,
                patient=patient,
                status=PharmacyTicketStatus.DISPENSED
            ).first()
            if dispensed_ticket:
                return JsonResponse({
                    'success': False,
                    'error': f'Receta {prescription_code} ya fue despachada'
                })
            return JsonResponse({
                'success': False,
                'error': 'Receta no encontrada o no pertenece a este paciente'
            })

        # Check if already checked in today
        today = timezone.now().date()
        existing_ticket = PharmacyTicket.objects.filter(
            prescription=prescription,
            date=today,
            status__in=[PharmacyTicketStatus.WAITING, PharmacyTicketStatus.CALLING, PharmacyTicketStatus.ATTENDING]
        ).first()

        if existing_ticket:
            return JsonResponse({
                'success': False,
                'error': f'Esta receta ya esta en cola. Ticket: F-{existing_ticket.ticket_number}'
            })

        # Create pharmacy ticket
        ticket_number = PharmacyTicket.generate_ticket_number()
        ticket = PharmacyTicket.objects.create(
            ticket_number=ticket_number,
            patient=patient,
            prescription=prescription,
            status=PharmacyTicketStatus.WAITING
        )

        return JsonResponse({
            'success': True,
            'ticket_number': f'F-{ticket_number}',
            'patient_name': f'{patient.first_name} {patient.last_name}',
            'prescription_number': prescription.prescription_number,
            'message': f'Turno F-{ticket_number} creado exitosamente'
        })

    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Datos invalidos'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@technician_required
def tech_pharmacy_ticket_call(request, pk):
    """Call a pharmacy ticket."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    from ui.models import PharmacyTicket, PharmacyTicketStatus, TechnicianAreaAssignment, TechnicianAreaType

    # Check if technician has an active area assignment
    assignment = TechnicianAreaAssignment.get_active_assignment(request.user, TechnicianAreaType.PHARMACY)
    if not assignment:
        return JsonResponse({
            'success': False,
            'error': 'Debe seleccionar un area de atencion antes de llamar pacientes'
        }, status=400)

    try:
        ticket = PharmacyTicket.objects.get(pk=pk)
        ticket.status = PharmacyTicketStatus.CALLING
        ticket.called_at = timezone.now()
        ticket.assigned_room = assignment.room
        ticket.save()

        return JsonResponse({
            'success': True,
            'message': f'Llamando a F-{ticket.ticket_number}',
            'room': assignment.room.name
        })
    except PharmacyTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'})


@technician_required
def tech_pharmacy_ticket_attend(request, pk):
    """Start attending a pharmacy ticket."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    from ui.models import PharmacyTicket, PharmacyTicketStatus

    try:
        ticket = PharmacyTicket.objects.get(pk=pk)
        ticket.status = PharmacyTicketStatus.ATTENDING
        ticket.attended_at = timezone.now()
        ticket.attended_by = request.user
        ticket.save()

        return JsonResponse({
            'success': True,
            'message': f'Atendiendo a F-{ticket.ticket_number}'
        })
    except PharmacyTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'})


@technician_required
def tech_pharmacy_ticket_dispense(request, pk):
    """Mark prescription as dispensed."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    from ui.models import PharmacyTicket, PharmacyTicketStatus

    try:
        ticket = PharmacyTicket.objects.get(pk=pk)
        ticket.status = PharmacyTicketStatus.DISPENSED
        ticket.completed_at = timezone.now()
        ticket.save()

        return JsonResponse({
            'success': True,
            'message': f'Receta despachada para F-{ticket.ticket_number}'
        })
    except PharmacyTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'})


@technician_required
def tech_assign_area(request):
    """Assign a technician to a service area/room."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    import json
    from ui.models import TechnicianAreaAssignment, TechnicianAreaType
    from departments.models import DepartmentRoom

    try:
        data = json.loads(request.body)
        room_id = data.get('room_id')
        area_type = data.get('area_type')

        if not room_id:
            return JsonResponse({'success': False, 'error': 'Debe seleccionar un area'})

        if not area_type or area_type not in [t.value for t in TechnicianAreaType]:
            return JsonResponse({'success': False, 'error': 'Tipo de area invalido'})

        # Get the room
        try:
            room = DepartmentRoom.objects.get(pk=room_id, is_active=True)
        except DepartmentRoom.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Area no encontrada'})

        today = timezone.now().date()
        now = timezone.now()

        # Deactivate any existing assignment for this user and area type today
        TechnicianAreaAssignment.objects.filter(
            user=request.user,
            area_type=area_type,
            date=today,
            is_active=True
        ).update(is_active=False, end_time=now.time())

        # Create new assignment
        assignment = TechnicianAreaAssignment.objects.create(
            user=request.user,
            room=room,
            area_type=area_type,
            date=today,
            start_time=now.time(),
            is_active=True
        )

        return JsonResponse({
            'success': True,
            'message': f'Asignado a {room.name}',
            'room_name': room.name,
            'room_id': room.id
        })

    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Datos invalidos'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@technician_required
def tech_unassign_area(request):
    """Remove a technician from their current service area."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    import json
    from ui.models import TechnicianAreaAssignment, TechnicianAreaType

    try:
        data = json.loads(request.body)
        area_type = data.get('area_type')

        if not area_type or area_type not in [t.value for t in TechnicianAreaType]:
            return JsonResponse({'success': False, 'error': 'Tipo de area invalido'})

        today = timezone.now().date()
        now = timezone.now()

        # Deactivate any existing assignment
        updated = TechnicianAreaAssignment.objects.filter(
            user=request.user,
            area_type=area_type,
            date=today,
            is_active=True
        ).update(is_active=False, end_time=now.time())

        if updated:
            return JsonResponse({
                'success': True,
                'message': 'Desasignado del area'
            })
        else:
            return JsonResponse({
                'success': False,
                'error': 'No tiene un area asignada actualmente'
            })

    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Datos invalidos'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@technician_required
def tech_lab_orders(request):
    """Technician lab orders view - search by order number."""
    context = get_tech_context(request)
    context.update({
        'title': 'Ordenes de Laboratorio',
        'active_nav': 'lab_orders',
    })

    from ui.models import LabOrder, LabOrderStatus, WaitingQueueTicket, ExamCategory

    today = timezone.now().date()

    # Get search parameter
    search_query = request.GET.get('orden', '').strip()
    orders = []
    search_error = None

    # Get patients being attended (ATTENDING tickets)
    attending_tickets = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='L',
        status='ATTENDING'
    ).select_related('patient')
    attending_patient_ids = set(t.patient_id for t in attending_tickets if t.patient_id)

    # Helper to build exam list for an order
    def build_exam_list(order):
        exam_list = []
        if order.items.exists():
            for item in order.items.all():
                exam_list.append({
                    'exam': item.exam,
                    'quantity': item.quantity,
                    'notes': item.notes
                })
        elif order.exam:
            exam_list.append({
                'exam': order.exam,
                'quantity': 1,
                'notes': ''
            })
        return exam_list

    # Get all orders that are IN_PROGRESS, COMPLETED or REPORTED (being worked on, finished, or validated)
    active_orders = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.LABORATORIO,
        status__in=[LabOrderStatus.IN_PROGRESS, LabOrderStatus.COMPLETED, LabOrderStatus.REPORTED]
    ).select_related('patient', 'exam', 'created_by').prefetch_related('items__exam').order_by('-ordered_at')[:50]

    for order in active_orders:
        order.exam_items = build_exam_list(order)
        orders.append(order)

    # Track order IDs already added
    added_order_ids = set(o.id for o in orders)

    if search_query:
        # Search for the order
        order = LabOrder.objects.filter(
            is_active=True,
            category=ExamCategory.LABORATORIO
        ).filter(
            Q(order_number__iexact=search_query) |
            Q(order_number__icontains=search_query)
        ).select_related('patient', 'exam', 'created_by').prefetch_related('items__exam').first()

        if order:
            # Check if already in the list
            if order.id in added_order_ids:
                pass  # Already shown
            # Check if order is expired
            elif order.is_expired:
                search_error = f'La orden "{order.order_number}" ha vencido (vencimiento: {order.expires_at.strftime("%d/%m/%Y") if order.expires_at else "N/A"})'
            # Check if order is already completed
            elif order.status in [LabOrderStatus.COMPLETED, LabOrderStatus.REPORTED]:
                search_error = f'La orden "{order.order_number}" ya fue completada y no puede volver a usarse'
            # Check if patient is being attended
            elif order.patient_id and order.patient_id in attending_patient_ids:
                order.exam_items = build_exam_list(order)
                orders.insert(0, order)  # Add to beginning
            else:
                patient_name = order.patient.full_name if order.patient else 'Desconocido'
                search_error = f'El paciente "{patient_name}" no tiene turno activo. Debe llamarlo desde la Sala de Espera primero.'
        else:
            search_error = f'No se encontro orden con numero "{search_query}"'

    # Get waiting queue for reference
    waiting_queue = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='L',
        status__in=['WAITING', 'CALLING']
    ).select_related('patient').order_by('arrived_at')

    context['orders'] = orders
    context['search_query'] = search_query
    context['search_error'] = search_error
    context['waiting_queue'] = waiting_queue
    context['queue_count'] = waiting_queue.count()
    context['attending_tickets'] = attending_tickets
    context['attending_count'] = attending_tickets.count()
    context['pending_count'] = len([o for o in orders if o.status == LabOrderStatus.PENDING]) if orders else 0
    context['in_progress_count'] = len([o for o in orders if o.status == LabOrderStatus.IN_PROGRESS]) if orders else 0
    context['statuses'] = LabOrderStatus.choices
    context['can_validate_lab'] = request.user.is_superuser or (
        hasattr(request.user, 'staff_profile') and
        getattr(request.user.staff_profile, 'can_validate_lab', False)
    )

    return render(request, "technician/lab_orders.html", context)


@technician_required
def tech_lab_results(request):
    """Technician lab results view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Resultados',
        'active_nav': 'lab_results',
    })

    from ui.models import LabOrder, LabOrderStatus, ExamCategory

    # Get reported lab orders
    results = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.LABORATORIO,
        status=LabOrderStatus.REPORTED
    ).select_related('patient', 'exam')

    # Filter by cedula if provided
    cedula = request.GET.get('cedula', '').strip()
    if cedula:
        results = results.filter(patient__identity_document__icontains=cedula)

    results = results.order_by('-reported_at')[:100]

    context['results'] = results

    return render(request, "technician/lab_results.html", context)


@technician_required
def tech_lab_enter_results(request):
    """Technician view for entering lab results by parameter."""
    context = get_tech_context(request)
    context.update({
        'title': 'Ingresar Resultados',
        'active_nav': 'lab_orders',
        'page_title': 'Ingresar Resultados de Laboratorio',
    })

    from ui.models import LabOrder, LabOrderStatus, LabParameter

    order_id = request.GET.get('order')
    if not order_id:
        return redirect('tech-lab-orders')

    try:
        order = LabOrder.objects.select_related('patient', 'exam').prefetch_related(
            'items__exam', 'results__parameter'
        ).get(pk=order_id)
    except LabOrder.DoesNotExist:
        return redirect('tech-lab-orders')

    # Get all parameters for the exams in this order
    exam_ids = []
    if order.items.exists():
        exam_ids = list(order.items.values_list('exam_id', flat=True))
    elif order.exam_id:
        exam_ids = [order.exam_id]

    parameters = LabParameter.objects.filter(
        exam_id__in=exam_ids,
        is_active=True
    ).select_related('exam').order_by('exam__name', 'order', 'name')

    # Get existing results
    existing_results = {r.parameter_id: r for r in order.results.all()}

    # Build parameters with results
    params_with_results = []
    for param in parameters:
        result = existing_results.get(param.id)
        params_with_results.append({
            'param': param,
            'result': result,
        })

    # Determine if results are read-only (COMPLETED or REPORTED cannot be modified)
    is_readonly = order.status in [LabOrderStatus.COMPLETED, LabOrderStatus.REPORTED]

    context['order'] = order
    context['parameters'] = params_with_results
    context['has_results'] = len(existing_results) > 0
    context['is_readonly'] = is_readonly
    context['can_validate_lab'] = request.user.is_superuser or (
        hasattr(request.user, 'staff_profile') and
        getattr(request.user.staff_profile, 'can_validate_lab', False)
    )

    return render(request, "technician/lab_enter_results.html", context)


@technician_required
def tech_lab_validation(request):
    """Bacteriologist validation view for lab results."""
    context = get_tech_context(request)
    context.update({
        'title': 'Validacion',
        'active_nav': 'lab_validation',
        'page_title': 'Validacion de Resultados',
    })

    from ui.models import LabOrder, LabOrderStatus, ExamCategory

    # Check permission
    can_validate = request.user.is_superuser or (
        hasattr(request.user, 'staff_profile') and
        getattr(request.user.staff_profile, 'can_validate_lab', False)
    )

    if not can_validate:
        context['no_permission'] = True
        context['pending_validation'] = []
        context['validated_today'] = []
        return render(request, "technician/lab_validation.html", context)

    # Get orders pending validation (COMPLETED but not REPORTED)
    pending_validation = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.LABORATORIO,
        status=LabOrderStatus.COMPLETED
    ).select_related('patient', 'exam').prefetch_related('results').order_by('-completed_at')

    # Get orders validated today
    from datetime import date
    today = date.today()
    validated_today = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.LABORATORIO,
        status=LabOrderStatus.REPORTED,
        reported_at__date=today
    ).select_related('patient', 'exam', 'reported_by').order_by('-reported_at')[:20]

    context['pending_validation'] = pending_validation
    context['validated_today'] = validated_today
    context['can_validate'] = can_validate

    return render(request, "technician/lab_validation.html", context)


@technician_required
def tech_lab_print(request, pk):
    """Print lab results."""
    from ui.models import LabOrder, LabParameter, GeneralSettings

    try:
        order = LabOrder.objects.select_related('patient', 'exam', 'reported_by').prefetch_related(
            'items__exam', 'results__parameter'
        ).get(pk=pk)
    except LabOrder.DoesNotExist:
        return HttpResponse("Orden no encontrada", status=404)

    # Get all parameters for the exams in this order
    exam_ids = []
    if order.items.exists():
        exam_ids = list(order.items.values_list('exam_id', flat=True))
    elif order.exam_id:
        exam_ids = [order.exam_id]

    parameters = LabParameter.objects.filter(
        exam_id__in=exam_ids,
        is_active=True
    ).select_related('exam').order_by('exam__name', 'order', 'name')

    # Get results
    existing_results = {r.parameter_id: r for r in order.results.all()}

    # Build results by exam
    results_by_exam = {}
    for param in parameters:
        exam_name = param.exam.name
        if exam_name not in results_by_exam:
            results_by_exam[exam_name] = []
        result = existing_results.get(param.id)
        results_by_exam[exam_name].append({
            'param': param,
            'result': result,
        })

    # Get hospital settings
    settings = GeneralSettings.objects.first()

    context = {
        'order': order,
        'results_by_exam': results_by_exam,
        'settings': settings,
        'printed_at': timezone.now(),
    }

    return render(request, "technician/lab_print.html", context)


@technician_required
def tech_samples(request):
    """Technician samples management view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Muestras',
        'active_nav': 'samples',
        'page_title': 'Gestion de Muestras',
    })

    from ui.models import LabOrder, LabOrderStatus

    # Get orders that need sample collection
    pending_samples = LabOrder.objects.filter(
        is_active=True,
        status__in=[LabOrderStatus.PENDING, LabOrderStatus.IN_PROGRESS],
        collected_at__isnull=True
    ).select_related('patient', 'exam').order_by('ordered_at')

    context['pending_samples'] = pending_samples

    return render(request, "technician/samples.html", context)


@technician_required
def tech_lab_samples(request, order_id):
    """View for taking samples for a specific lab order."""
    from ui.models import LabOrder, LabOrderStatus, WaitingQueueTicket

    context = get_tech_context(request)

    try:
        order = LabOrder.objects.select_related('patient', 'exam', 'created_by').prefetch_related('items__exam').get(pk=order_id)
    except LabOrder.DoesNotExist:
        return render(request, "technician/lab_samples.html", {
            **context,
            'error': 'Orden no encontrada',
            'title': 'Error',
        })

    # Check if order is expired
    if order.is_expired:
        return render(request, "technician/lab_samples.html", {
            **context,
            'error': f'Esta orden ha vencido (vencimiento: {order.expires_at.strftime("%d/%m/%Y") if order.expires_at else "N/A"}). No se pueden tomar más muestras.',
            'title': 'Orden Vencida',
        })

    # Check if order is already completed
    if order.status in [LabOrderStatus.COMPLETED, LabOrderStatus.REPORTED]:
        return render(request, "technician/lab_samples.html", {
            **context,
            'error': 'Esta orden ya fue completada y reportada. No se puede modificar.',
            'title': 'Orden Completada',
        })

    # Check if patient is being attended (has attending ticket)
    today = timezone.now().date()
    attending_ticket = None
    if order.patient:
        attending_ticket = WaitingQueueTicket.objects.filter(
            patient=order.patient,
            date=today,
            prefix='L',
            status='ATTENDING'
        ).first()

    # Handle POST - mark sample as collected or save values
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'collect_sample':
            exam_item_id = request.POST.get('exam_id')

            if exam_item_id:
                # Individual item - mark that specific item
                from ui.models import LabOrderItem
                try:
                    item = LabOrderItem.objects.get(pk=exam_item_id, order=order)
                    item.sample_collected = True
                    item.collected_at = timezone.now()
                    item.collected_by = request.user
                    item.save()
                except LabOrderItem.DoesNotExist:
                    pass
            else:
                # Single exam order (no items) - mark order as collected
                order.collected_at = timezone.now()
                if hasattr(order, 'collected_by'):
                    order.collected_by = request.user
                order.save()

            # Update order status if not already in progress
            if order.status == LabOrderStatus.PENDING:
                order.status = LabOrderStatus.IN_PROGRESS
                order.save()

            # Check if ALL samples for this order are now collected
            # Use fresh query to get accurate count
            from ui.models import LabOrderItem
            all_samples_collected = False
            total_items = LabOrderItem.objects.filter(order_id=order.id).count()
            if total_items > 0:
                # Multiple items - check all items with fresh query
                pending_items = LabOrderItem.objects.filter(order_id=order.id, sample_collected=False).count()
                all_samples_collected = pending_items == 0
            else:
                # Single exam - refresh order and check
                order.refresh_from_db()
                all_samples_collected = order.collected_at is not None

            # If all samples are collected, complete the ticket and mark order as completed
            if all_samples_collected:
                # Mark order as completed (all samples taken, ready for results entry)
                order.status = LabOrderStatus.COMPLETED
                order.save()

                # Complete the ticket so patient can leave
                if order.patient_id:
                    # Find any ATTENDING ticket for this patient (most recent)
                    attending_ticket = WaitingQueueTicket.objects.filter(
                        patient_id=order.patient_id,
                        prefix='L',
                        status='ATTENDING'
                    ).order_by('-date', '-arrived_at').first()
                    if attending_ticket:
                        attending_ticket.status = 'COMPLETED'
                        attending_ticket.completed_at = timezone.now()
                        attending_ticket.save()

            # Refresh page
            return redirect('tech-lab-samples', order_id=order_id)

        elif action == 'save_values':
            # Save parameter values
            from ui.models import LabParameter, LabResult, ResultFlag
            saved_count = 0
            for key, value in request.POST.items():
                if key.startswith('param_'):
                    try:
                        param_id = int(key.replace('param_', ''))
                        param = LabParameter.objects.get(pk=param_id)
                        value = value.strip()
                        if value:
                            # Create or update result
                            result, created = LabResult.objects.update_or_create(
                                order=order,
                                parameter=param,
                                defaults={
                                    'value': value,
                                    'value_numeric': float(value) if value.replace('.', '').replace('-', '').isdigit() else None,
                                    'entered_by': request.user,
                                }
                            )
                            saved_count += 1
                    except (ValueError, LabParameter.DoesNotExist):
                        pass

            # Update order status to in progress if still pending
            if order.status == LabOrderStatus.PENDING:
                order.status = LabOrderStatus.IN_PROGRESS
                order.save()

            from django.contrib import messages
            if saved_count > 0:
                messages.success(request, f'{saved_count} resultado(s) guardado(s) correctamente')
            else:
                messages.info(request, 'No se encontraron valores para guardar')

            return redirect('tech-lab-samples', order_id=order_id)

    # Get exams in this order - check items first, then single exam field
    from ui.models import LabParameter, LabResult
    order_exams = []
    if order.items.exists():
        for item in order.items.all():
            # Get parameters for this exam
            parameters = LabParameter.objects.filter(exam=item.exam, is_active=True).order_by('order', 'name')
            # Get existing results for this order
            existing_results = {r.parameter_id: r for r in order.results.filter(parameter__exam=item.exam)}
            params_with_values = []
            for param in parameters:
                result = existing_results.get(param.id)
                params_with_values.append({
                    'parameter': param,
                    'value': result.value if result else '',
                    'value_numeric': result.value_numeric if result else None,
                })
            # Check if all parameters have values
            all_saved = params_with_values and all(p['value'] for p in params_with_values)
            order_exams.append({
                'id': item.id,
                'exam': item.exam,
                'sample_collected': item.sample_collected,
                'collected_at': item.collected_at,
                'parameters': params_with_values,
                'all_values_saved': all_saved,
            })
    elif order.exam:
        # Get parameters for single exam
        parameters = LabParameter.objects.filter(exam=order.exam, is_active=True).order_by('order', 'name')
        existing_results = {r.parameter_id: r for r in order.results.filter(parameter__exam=order.exam)}
        params_with_values = []
        for param in parameters:
            result = existing_results.get(param.id)
            params_with_values.append({
                'parameter': param,
                'value': result.value if result else '',
                'value_numeric': result.value_numeric if result else None,
            })
        # Check if all parameters have values
        all_saved = params_with_values and all(p['value'] for p in params_with_values)
        order_exams.append({
            'id': None,
            'exam': order.exam,
            'sample_collected': order.collected_at is not None,
            'collected_at': order.collected_at,
            'parameters': params_with_values,
            'all_values_saved': all_saved,
        })

    context.update({
        'title': f'Tomar Muestras - Orden #{order.order_number}',
        'active_nav': 'lab_orders',
        'page_title': 'Tomar Muestras',
        'order': order,
        'order_exams': order_exams,
        'attending_ticket': attending_ticket,
        'can_collect': attending_ticket is not None or request.user.is_superuser,
    })

    return render(request, "technician/lab_samples.html", context)


@technician_required
def tech_lab_waiting_room(request):
    """Lab technician waiting room - patients waiting for sample collection."""
    from ui.models import WaitingQueueTicket, LabOrder, LabOrderStatus, ExamCategory, TechnicianAreaAssignment, TechnicianAreaType
    from departments.models import DepartmentRoom

    today = timezone.now().date()
    context = get_tech_context(request)

    # Check for active area assignment
    current_assignment = TechnicianAreaAssignment.get_active_assignment(
        request.user, TechnicianAreaType.LAB
    )
    context['current_assignment'] = current_assignment

    # Get available lab areas for assignment
    available_rooms = DepartmentRoom.objects.filter(
        room_type='LAB',
        is_active=True
    ).order_by('name')
    context['available_rooms'] = available_rooms

    # Get lab tickets (prefix L)
    waiting_tickets = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='L',
        status__in=['WAITING', 'CALLING', 'ATTENDING']
    ).select_related('patient', 'assigned_room').order_by('arrived_at')

    # Separate by status
    calling_ticket = waiting_tickets.filter(status='CALLING').first()
    attending_tickets = waiting_tickets.filter(status='ATTENDING')
    waiting_only = waiting_tickets.filter(status='WAITING')

    # Get recently completed
    recently_completed = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='L',
        status='COMPLETED'
    ).select_related('patient', 'assigned_room').order_by('-completed_at')[:10]

    # Get pending lab orders
    pending_orders = LabOrder.objects.filter(
        is_active=True,
        status=LabOrderStatus.PENDING,
        category=ExamCategory.LABORATORIO
    ).select_related('patient', 'exam').order_by('ordered_at')[:20]

    context.update({
        'title': 'Sala de Espera',
        'active_nav': 'lab_waiting_room',
        'waiting_tickets': waiting_only,
        'calling_ticket': calling_ticket,
        'attending_tickets': attending_tickets,
        'recently_completed': recently_completed,
        'pending_orders': pending_orders,
        'waiting_count': waiting_only.count(),
        'calling_count': 1 if calling_ticket else 0,
        'attending_count': attending_tickets.count(),
        'area_type': 'LAB',
    })
    return render(request, "technician/lab_waiting_room.html", context)


@technician_required
def tech_lab_ticket_call(request, pk):
    """Call a lab waiting room ticket."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    from ui.models import WaitingQueueTicket, TechnicianAreaAssignment, TechnicianAreaType

    # Check if technician has an active area assignment
    assignment = TechnicianAreaAssignment.get_active_assignment(request.user, TechnicianAreaType.LAB)
    if not assignment:
        return JsonResponse({
            'success': False,
            'error': 'Debe seleccionar un area de atencion antes de llamar pacientes'
        }, status=400)

    today = timezone.now().date()

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, prefix='L', date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    if ticket.status not in ['WAITING', 'CALLING']:
        return JsonResponse({'success': False, 'error': 'Este ticket ya fue procesado'}, status=400)

    # Set any other calling ticket back to waiting (only for this technician's room)
    WaitingQueueTicket.objects.filter(
        prefix='L',
        date=today,
        status='CALLING',
        assigned_room=assignment.room
    ).exclude(pk=pk).update(status='WAITING', called_at=None, assigned_room=None)

    # Call this ticket
    ticket.status = 'CALLING'
    ticket.called_at = timezone.now()
    ticket.assigned_room = assignment.room
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Llamando L-{ticket.ticket_number}',
        'room': assignment.room.name
    })


@technician_required
def tech_lab_ticket_attend(request, pk):
    """Start attending a lab waiting room ticket."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    from ui.models import WaitingQueueTicket

    today = timezone.now().date()

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, prefix='L', date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    if ticket.status not in ['CALLING', 'WAITING']:
        return JsonResponse({'success': False, 'error': 'Este ticket ya fue procesado'}, status=400)

    ticket.status = 'ATTENDING'
    ticket.attended_at = timezone.now()
    ticket.attended_by = request.user
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Atendiendo L-{ticket.ticket_number}'
    })


@technician_required
def tech_imaging_orders(request):
    """Technician imaging orders view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Ordenes de Imagenes',
        'active_nav': 'imaging_orders',
    })

    from ui.models import LabOrder, LabOrderStatus, WaitingQueueTicket, ExamCategory

    today = timezone.now().date()

    # Get search parameter
    search_query = request.GET.get('orden', '').strip()
    orders = []
    search_error = None

    # Get patients being attended (ATTENDING tickets for imaging - prefix I)
    attending_tickets = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='I',
        status='ATTENDING'
    ).select_related('patient')
    attending_patient_ids = set(t.patient_id for t in attending_tickets if t.patient_id)

    # Helper to build exam list for an order
    def build_exam_list(order):
        exam_list = []
        if order.items.exists():
            for item in order.items.all():
                exam_list.append({
                    'exam': item.exam,
                    'quantity': item.quantity,
                    'notes': item.notes
                })
        elif order.exam:
            exam_list.append({
                'exam': order.exam,
                'quantity': 1,
                'notes': ''
            })
        return exam_list

    # Get all orders that are IN_PROGRESS, COMPLETED or REPORTED
    active_orders = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.IMAGENES,
        status__in=[LabOrderStatus.IN_PROGRESS, LabOrderStatus.COMPLETED, LabOrderStatus.REPORTED]
    ).select_related('patient', 'exam', 'created_by').prefetch_related('items__exam').order_by('-ordered_at')[:50]

    for order in active_orders:
        order.exam_items = build_exam_list(order)
        orders.append(order)

    # Track order IDs already added
    added_order_ids = set(o.id for o in orders)

    if search_query:
        # Search for the order
        order = LabOrder.objects.filter(
            is_active=True,
            category=ExamCategory.IMAGENES
        ).filter(
            Q(order_number__iexact=search_query) |
            Q(order_number__icontains=search_query)
        ).select_related('patient', 'exam', 'created_by').prefetch_related('items__exam').first()

        if order:
            if order.id in added_order_ids:
                pass  # Already shown
            elif order.is_expired:
                search_error = f'La orden "{order.order_number}" ha vencido'
            elif order.status in [LabOrderStatus.COMPLETED, LabOrderStatus.REPORTED]:
                search_error = f'La orden "{order.order_number}" ya fue completada'
            elif order.patient_id and order.patient_id in attending_patient_ids:
                order.exam_items = build_exam_list(order)
                orders.insert(0, order)
            else:
                patient_name = order.patient.full_name if order.patient else 'Desconocido'
                search_error = f'El paciente "{patient_name}" no tiene turno activo. Debe llamarlo desde la Sala de Espera primero.'
        else:
            search_error = f'No se encontro orden con numero "{search_query}"'

    # Get waiting queue for reference
    waiting_queue = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='I',
        status__in=['WAITING', 'CALLING']
    ).select_related('patient').order_by('arrived_at')

    context['orders'] = orders
    context['search_query'] = search_query
    context['search_error'] = search_error
    context['waiting_queue'] = waiting_queue
    context['queue_count'] = waiting_queue.count()
    context['attending_tickets'] = attending_tickets
    context['attending_count'] = attending_tickets.count()
    context['pending_count'] = len([o for o in orders if o.status == LabOrderStatus.PENDING]) if orders else 0
    context['in_progress_count'] = len([o for o in orders if o.status == LabOrderStatus.IN_PROGRESS]) if orders else 0
    context['statuses'] = LabOrderStatus.choices
    context['can_validate_imaging'] = request.user.is_superuser or (
        hasattr(request.user, 'staff_profile') and
        getattr(request.user.staff_profile, 'can_validate_imaging', False)
    )

    return render(request, "technician/imaging_orders.html", context)


@technician_required
def tech_imaging_results(request):
    """Technician imaging results view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Resultados de Imagenes',
        'active_nav': 'imaging_results',
    })

    from ui.models import LabOrder, LabOrderStatus, ExamCategory

    # Get reported imaging orders
    results = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.IMAGENES,
        status=LabOrderStatus.REPORTED
    ).select_related('patient', 'exam')

    # Filter by cedula if provided
    cedula = request.GET.get('cedula', '').strip()
    if cedula:
        results = results.filter(patient__identity_document__icontains=cedula)

    results = results.order_by('-reported_at')[:100]

    context['results'] = results

    return render(request, "technician/imaging_results.html", context)


@technician_required
def tech_imaging_validation(request):
    """Radiologist validation view for imaging results."""
    context = get_tech_context(request)
    context.update({
        'title': 'Validacion de Imagenes',
        'active_nav': 'imaging_validation',
        'page_title': 'Validacion de Estudios de Imagen',
    })

    from ui.models import LabOrder, LabOrderStatus, ExamCategory

    # Check permission
    can_validate = request.user.is_superuser or (
        hasattr(request.user, 'staff_profile') and
        getattr(request.user.staff_profile, 'can_validate_imaging', False)
    )

    if not can_validate:
        context['no_permission'] = True
        context['pending_validation'] = []
        context['validated_today'] = []
        return render(request, "technician/imaging_validation.html", context)

    # Get orders pending validation (COMPLETED but not REPORTED)
    pending_validation = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.IMAGENES,
        status=LabOrderStatus.COMPLETED
    ).select_related('patient', 'exam').order_by('-completed_at')

    # Get orders validated today
    from datetime import date
    today = date.today()
    validated_today = LabOrder.objects.filter(
        is_active=True,
        category=ExamCategory.IMAGENES,
        status=LabOrderStatus.REPORTED,
        reported_at__date=today
    ).select_related('patient', 'exam', 'reported_by').order_by('-reported_at')[:20]

    context['pending_validation'] = pending_validation
    context['validated_today'] = validated_today
    context['can_validate'] = can_validate

    return render(request, "technician/imaging_validation.html", context)


@technician_required
def tech_imaging_report(request, pk):
    """View for radiologist to enter diagnostic interpretation."""
    context = get_tech_context(request)

    from ui.models import LabOrder, LabOrderStatus, ExamCategory, ImagingAttachment, LabOrderItem

    try:
        order = LabOrder.objects.select_related('patient', 'exam', 'completed_by').prefetch_related(
            'items__exam', 'items__attachments'
        ).get(pk=pk)
    except LabOrder.DoesNotExist:
        return redirect('tech-imaging-orders')

    if order.category not in [ExamCategory.IMAGENES, ExamCategory.FUNCION_ORGANICA]:
        return redirect('tech-imaging-orders')

    # Check permission for validation
    can_validate = request.user.is_superuser or (
        hasattr(request.user, 'staff_profile') and
        getattr(request.user.staff_profile, 'can_validate_imaging', False)
    )

    # Get order items (exams) with their attachments
    order_items = order.items.select_related('exam').prefetch_related('attachments').all()

    # Get attachments not linked to specific items (legacy/fallback)
    attachments = ImagingAttachment.objects.filter(order=order, order_item__isnull=True).order_by('uploaded_at')

    context.update({
        'title': f'Informe - {order.order_number}',
        'active_nav': 'imaging_orders',
        'page_title': '',
        'order': order,
        'order_items': order_items,
        'can_validate_imaging': can_validate,
        'attachments': attachments,
    })

    return render(request, "technician/imaging_report.html", context)


@technician_required
def tech_imaging_images(request, pk):
    """View for technologist to manage uploaded images (add more, send to specialist)."""
    context = get_tech_context(request)

    from ui.models import LabOrder, LabOrderStatus, ExamCategory, ImagingAttachment

    try:
        order = LabOrder.objects.select_related('patient', 'exam', 'completed_by').prefetch_related('items__exam').get(pk=pk)
    except LabOrder.DoesNotExist:
        return redirect('tech-imaging-orders')

    if order.category != ExamCategory.IMAGENES:
        return redirect('tech-imaging-orders')

    # Only allow technologists (non-validators) to access this page
    can_validate = request.user.is_superuser or (
        hasattr(request.user, 'staff_profile') and
        getattr(request.user.staff_profile, 'can_validate_imaging', False)
    )
    if can_validate:
        # Specialists should use the report page
        return redirect('tech-imaging-report', pk=pk)

    # Get uploaded images/attachments
    attachments = ImagingAttachment.objects.filter(order=order).order_by('uploaded_at')

    context.update({
        'title': f'Imágenes - {order.order_number}',
        'active_nav': 'imaging_orders',
        'page_title': 'Gestión de Imágenes',
        'order': order,
        'attachments': attachments,
    })

    return render(request, "technician/imaging_images.html", context)


@technician_required
def tech_imaging_print(request, pk):
    """Print imaging report."""
    from ui.models import LabOrder, GeneralSettings

    try:
        order = LabOrder.objects.select_related('patient', 'exam', 'reported_by').get(pk=pk)
    except LabOrder.DoesNotExist:
        return HttpResponse("Orden no encontrada", status=404)

    # Get hospital settings
    settings = GeneralSettings.objects.first()

    context = {
        'order': order,
        'settings': settings,
        'printed_at': timezone.now(),
    }

    return render(request, "technician/imaging_print.html", context)


@technician_required
def tech_imaging_waiting_room(request):
    """Imaging technician waiting room - patients waiting for imaging studies."""
    from ui.models import WaitingQueueTicket, LabOrder, LabOrderStatus, ExamCategory, TechnicianAreaAssignment, TechnicianAreaType
    from departments.models import DepartmentRoom

    today = timezone.now().date()
    context = get_tech_context(request)

    # Check for active area assignment
    current_assignment = TechnicianAreaAssignment.get_active_assignment(
        request.user, TechnicianAreaType.IMAGING
    )
    context['current_assignment'] = current_assignment

    # Get available imaging areas for assignment
    available_rooms = DepartmentRoom.objects.filter(
        room_type='IMAGING',
        is_active=True
    ).order_by('name')
    context['available_rooms'] = available_rooms

    # Get imaging tickets (prefix I)
    waiting_tickets = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='I',
        status__in=['WAITING', 'CALLING', 'ATTENDING']
    ).select_related('patient', 'assigned_room').order_by('arrived_at')

    # Separate by status
    calling_ticket = waiting_tickets.filter(status='CALLING').first()
    attending_tickets = waiting_tickets.filter(status='ATTENDING')
    waiting_only = waiting_tickets.filter(status='WAITING')

    # Get recently completed
    recently_completed = WaitingQueueTicket.objects.filter(
        date=today,
        prefix='I',
        status='COMPLETED'
    ).select_related('patient', 'assigned_room').order_by('-completed_at')[:10]

    # Get pending imaging orders
    pending_orders = LabOrder.objects.filter(
        is_active=True,
        status=LabOrderStatus.PENDING,
        category=ExamCategory.IMAGENES
    ).select_related('patient', 'exam').order_by('ordered_at')[:20]

    context.update({
        'title': 'Sala de Espera',
        'active_nav': 'imaging_waiting_room',
        'waiting_tickets': waiting_only,
        'calling_ticket': calling_ticket,
        'attending_tickets': attending_tickets,
        'recently_completed': recently_completed,
        'pending_orders': pending_orders,
        'waiting_count': waiting_only.count(),
        'calling_count': 1 if calling_ticket else 0,
        'attending_count': attending_tickets.count(),
        'area_type': 'IMAGING',
    })
    return render(request, "technician/imaging_waiting_room.html", context)


@technician_required
def tech_imaging_ticket_call(request, pk):
    """Call an imaging waiting room ticket."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    from ui.models import WaitingQueueTicket, TechnicianAreaAssignment, TechnicianAreaType

    # Check if technician has an active area assignment
    assignment = TechnicianAreaAssignment.get_active_assignment(request.user, TechnicianAreaType.IMAGING)
    if not assignment:
        return JsonResponse({
            'success': False,
            'error': 'Debe seleccionar un area de atencion antes de llamar pacientes'
        }, status=400)

    today = timezone.now().date()

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, prefix='I', date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    if ticket.status not in ['WAITING', 'CALLING']:
        return JsonResponse({'success': False, 'error': 'Este ticket ya fue procesado'}, status=400)

    # Set any other calling ticket back to waiting (only for this technician's room)
    WaitingQueueTicket.objects.filter(
        prefix='I',
        date=today,
        status='CALLING',
        assigned_room=assignment.room
    ).exclude(pk=pk).update(status='WAITING', called_at=None, assigned_room=None)

    # Call this ticket
    ticket.status = 'CALLING'
    ticket.called_at = timezone.now()
    ticket.assigned_room = assignment.room
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Llamando I-{ticket.ticket_number}',
        'room': assignment.room.name
    })


@technician_required
def tech_imaging_ticket_attend(request, pk):
    """Start attending an imaging waiting room ticket."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    from ui.models import WaitingQueueTicket

    today = timezone.now().date()

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, prefix='I', date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    if ticket.status not in ['CALLING', 'WAITING']:
        return JsonResponse({'success': False, 'error': 'Este ticket ya fue procesado'}, status=400)

    ticket.status = 'ATTENDING'
    ticket.attended_at = timezone.now()
    ticket.attended_by = request.user
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Atendiendo I-{ticket.ticket_number}'
    })


@technician_required
def tech_messages(request):
    """Technician messages view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Mensajes',
        'active_nav': 'messages',
    })
    return render(request, "technician/messages.html", context)


@technician_required
def tech_email(request):
    """Technician email view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Correo',
        'active_nav': 'email',
        'page_title': 'Correo Electronico',
    })
    return render(request, "technician/email.html", context)


@technician_required
def tech_reviews(request):
    """Technician reviews view."""
    context = get_tech_context(request)

    tech = context.get('tech') or context.get('technician') or context.get('staff')
    tech_department = None
    if tech and getattr(tech, 'job_position', None):
        tech_department = tech.job_position.department

    empty_stats = {
        'avg_rating': 0, 'total_reviews': 0,
        'five_star': 0, 'four_star': 0, 'three_star': 0, 'two_star': 0, 'one_star': 0,
        'this_month': 0, 'recommendation_rate': 0, 'satisfaction_rate': 0,
    }
    context.update({
        'title': 'Resenas',
        'active_nav': 'reviews',
        'tech_department': tech_department,
        'profile_reviews': [],
        'dept_reviews': [],
        'profile_stats': dict(empty_stats),
        'dept_stats': dict(empty_stats),
    })
    return render(request, "technician/reviews.html", context)


@technician_required
def tech_surveys(request):
    """Technician surveys view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Encuestas',
        'active_nav': 'surveys',
    })
    return render(request, "technician/surveys.html", context)


@technician_required
def tech_profile(request):
    """Technician profile view."""
    context = get_tech_context(request)
    context.update({
        'title': 'Perfil',
        'active_nav': 'profile',
        'stats': {
            'sales_today': 0,
            'tickets_attended': 0,
            'samples_processed': 0,
        }
    })
    return render(request, "technician/profile.html", context)


@technician_required
def tech_support(request):
    """Technician support view."""
    from ui.models import SupportTicket, SupportFAQ
    context = get_tech_context(request)
    context.update({
        'title': 'Centro de Soporte',
        'active_nav': 'support',
        'tickets': SupportTicket.objects.filter(created_by=request.user).order_by('-created_at'),
        'faqs': SupportFAQ.objects.filter(is_active=True).filter(
            Q(target_role='') | Q(target_role='TECHNICIAN')
        ),
    })
    return render(request, "technician/support.html", context)


@technician_required
def tech_profile_photo(request):
    """API endpoint to upload technician profile photo."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        staff = request.user.staff_profile
    except:
        return JsonResponse({'success': False, 'error': 'Perfil no encontrado'}, status=404)

    try:
        photo = request.FILES.get('photo')
        if not photo:
            return JsonResponse({'success': False, 'error': 'No se selecciono ninguna imagen'}, status=400)

        # Validate file type
        allowed_types = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
        if photo.content_type not in allowed_types:
            return JsonResponse({'success': False, 'error': 'Tipo de archivo no permitido. Use JPG, PNG, GIF o WEBP.'}, status=400)

        # Validate file size (max 5MB)
        max_size = 5 * 1024 * 1024
        if photo.size > max_size:
            return JsonResponse({'success': False, 'error': 'El archivo es demasiado grande. Maximo 5MB.'}, status=400)

        # Delete old photo if exists
        from django.core.files.storage import default_storage
        from staff.models import MedicalStaff
        import os

        old_photo = staff.photo
        if old_photo:
            old_photo.delete(save=False)

        # Generate unique filename
        ext = os.path.splitext(photo.name)[1]
        filename = f"staff_photos/tech_{staff.pk}{ext}"

        # Save file to storage
        saved_name = default_storage.save(filename, photo)

        # Update database directly
        MedicalStaff.objects.filter(pk=staff.pk).update(photo=saved_name)

        # Refresh staff to get the new photo URL
        staff.refresh_from_db()

        return JsonResponse({
            'success': True,
            'message': 'Foto actualizada exitosamente',
            'photo_url': staff.photo.url if staff.photo else None
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@technician_required
def tech_notifications(request):
    """Technician notifications page."""
    from ui.models import Notification

    context = get_tech_context(request)

    # Get base queryset
    notifications_qs = Notification.objects.filter(user=request.user).order_by('-created_at')

    # Count unread notifications before slicing
    unread_count = notifications_qs.filter(is_read=False).count()

    # Now slice for display
    notifications = list(notifications_qs[:50])

    context.update({
        'title': 'Notificaciones',
        'active_nav': 'notifications',
        'notifications': notifications,
        'unread_count': unread_count,
    })
    return render(request, "technician/notifications.html", context)


@login_required
def global_search_api(request):
    """API endpoint for global search - returns patients, doctors, and staff."""
    query = request.GET.get('q', '').strip()
    if len(query) < 2:
        return JsonResponse({'results': []})

    from staff.models import MedicalStaff, StaffType

    results = {
        'patients': [],
        'doctors': [],
        'staff': []
    }

    # Search patients
    patients = Patient.objects.filter(
        Q(first_name__icontains=query) |
        Q(last_name__icontains=query) |
        Q(identity_document__icontains=query)
    )[:5]

    for p in patients:
        results['patients'].append({
            'id': p.id,
            'name': f"{p.first_name} {p.last_name}",
            'detail': p.identity_document,
            'initials': f"{p.first_name[0] if p.first_name else ''}{p.last_name[0] if p.last_name else ''}".upper(),
            'url': f"/admin/pacientes/{p.id}/"
        })

    # Search doctors
    doctors = MedicalStaff.objects.filter(
        Q(first_name__icontains=query) |
        Q(last_name__icontains=query),
        staff_type=StaffType.DOCTOR,
        is_active=True
    )[:5]

    for d in doctors:
        results['doctors'].append({
            'id': d.id,
            'name': f"Dr. {d.first_name} {d.last_name}",
            'detail': d.specialty or 'Médico',
            'initials': f"{d.first_name[0] if d.first_name else ''}{d.last_name[0] if d.last_name else ''}".upper(),
            'url': f"/admin/staff/doctor/{d.id}/detail/"
        })

    # Search staff (non-doctors)
    staff = MedicalStaff.objects.filter(
        Q(first_name__icontains=query) |
        Q(last_name__icontains=query),
        is_active=True
    ).exclude(staff_type=StaffType.DOCTOR)[:5]

    for s in staff:
        results['staff'].append({
            'id': s.id,
            'name': f"{s.first_name} {s.last_name}",
            'detail': s.get_staff_type_display() if hasattr(s, 'get_staff_type_display') else 'Personal',
            'initials': f"{s.first_name[0] if s.first_name else ''}{s.last_name[0] if s.last_name else ''}".upper(),
            'url': f"/admin/staff/employee/{s.id}/detail/"
        })

    return JsonResponse(results)


# ============================================================================
# CAJA / RECEPTION QUEUE API VIEWS
# ============================================================================

@nurse_required
def api_caja_available(request):
    """Get all available cajas for selection."""
    from ui.models import Caja, CajaAssignment

    today = timezone.now().date()

    # Get user's current caja assignment
    user_assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).select_related('caja').first()
    current_caja_id = user_assignment.caja.id if user_assignment else None

    cajas = Caja.objects.filter(is_active=True).order_by('number')
    cajas_data = []

    for caja in cajas:
        # Get today's active assignment for this caja
        assignment = CajaAssignment.objects.filter(
            caja=caja,
            date=today,
            is_active=True
        ).select_related('user').first()

        is_current = caja.id == current_caja_id
        is_taken_by_other = assignment and assignment.user != request.user

        cajas_data.append({
            'id': caja.id,
            'number': caja.number,
            'name': caja.name,
            'location': caja.location,
            'is_current': is_current,
            'is_available': not is_taken_by_other and not is_current,
            'assigned_to': f"{assignment.user.first_name} {assignment.user.last_name}" if is_taken_by_other else None,
        })

    return JsonResponse({'success': True, 'cajas': cajas_data, 'current_caja_id': current_caja_id})


@nurse_required
@require_POST
def api_caja_assign(request):
    """Assign the current user to a caja."""
    import json
    from ui.models import Caja, CajaAssignment
    from django.utils import timezone

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    caja_id = data.get('caja_id')
    if not caja_id:
        return JsonResponse({'success': False, 'error': 'Se requiere caja_id'}, status=400)

    try:
        caja = Caja.objects.get(id=caja_id, is_active=True)
    except Caja.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Caja no encontrada'}, status=404)

    today = timezone.now().date()
    now = timezone.now().time()

    # Check if caja is already assigned to someone else today
    existing = CajaAssignment.objects.filter(
        caja=caja,
        date=today,
        is_active=True
    ).exclude(user=request.user).first()

    if existing:
        return JsonResponse({
            'success': False,
            'error': f'Esta caja ya esta asignada a {existing.user.first_name} {existing.user.last_name}'
        }, status=400)

    # End any previous assignment for this user today
    CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).update(is_active=False, end_time=now)

    # Create new assignment
    assignment = CajaAssignment.objects.create(
        caja=caja,
        user=request.user,
        date=today,
        start_time=now,
        is_active=True
    )

    return JsonResponse({
        'success': True,
        'message': f'Asignado a Caja {caja.number}',
        'assignment': {
            'id': assignment.id,
            'caja_number': caja.number,
            'caja_name': caja.name or f'Caja {caja.number}',
        }
    })


@nurse_required
@require_POST
def api_caja_leave(request):
    """Leave the current caja assignment."""
    from ui.models import CajaAssignment
    from django.utils import timezone

    today = timezone.now().date()
    now = timezone.now().time()

    updated = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).update(is_active=False, end_time=now)

    if updated:
        return JsonResponse({'success': True, 'message': 'Ha dejado la caja'})
    else:
        return JsonResponse({'success': False, 'error': 'No tiene caja asignada'}, status=400)


@nurse_required
def api_caja_tickets(request):
    """List tickets for the current user's caja or create a new ticket."""
    import json
    from ui.models import Caja, CajaAssignment, WaitingQueueTicket
    from patients.models import Patient
    from django.utils import timezone

    today = timezone.now().date()

    # Get current assignment
    assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).select_related('caja').first()

    if not assignment:
        return JsonResponse({'success': False, 'error': 'No tiene caja asignada'}, status=400)

    if request.method == "GET":
        # List tickets for this caja (or all cajas if show_all=true)
        status_filter = request.GET.get('status', 'WAITING,CALLING')
        statuses = [s.strip() for s in status_filter.split(',')]
        show_all = request.GET.get('all', 'false').lower() == 'true'

        if show_all:
            # Show tickets from all cajas
            tickets = WaitingQueueTicket.objects.filter(
                date=today,
                status__in=statuses
            ).select_related('patient', 'caja').order_by('arrived_at')
        else:
            # Show tickets only from current caja
            tickets = WaitingQueueTicket.objects.filter(
                caja=assignment.caja,
                date=today,
                status__in=statuses
            ).select_related('patient').order_by('arrived_at')

        ticket_list = []
        for t in tickets:
            ticket_data = {
                'id': t.id,
                'ticket_number': t.ticket_number,
                'prefix': t.prefix,
                'patient_name': t.patient.full_name if t.patient else t.patient_name or 'Paciente Nuevo',
                'patient_cedula': t.patient.cedula if t.patient else t.patient_cedula,
                'is_registered': t.is_registered,
                'status': t.status,
                'arrived_at': t.arrived_at.strftime('%H:%M'),
                'called_at': t.called_at.strftime('%H:%M') if t.called_at else None,
            }
            if show_all:
                ticket_data['caja_number'] = t.caja.number
                ticket_data['caja_name'] = t.caja.name or f'Caja {t.caja.number}'
            ticket_list.append(ticket_data)

        return JsonResponse({'success': True, 'tickets': ticket_list})

    elif request.method == "POST":
        # Create new ticket
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

        patient_cedula = data.get('cedula', '').strip()
        patient_name = data.get('name', '').strip()

        # Try to find existing patient
        patient = None
        is_registered = False
        if patient_cedula:
            try:
                patient = Patient.objects.get(cedula=patient_cedula)
                is_registered = True
                patient_name = patient.full_name
            except Patient.DoesNotExist:
                pass

        # Generate ticket number
        last_ticket = WaitingQueueTicket.objects.filter(
            date=today,
            prefix='R'
        ).order_by('-id').first()

        if last_ticket:
            try:
                last_num = int(last_ticket.ticket_number.replace('R-', ''))
                new_num = last_num + 1
            except ValueError:
                new_num = 1
        else:
            new_num = 1

        ticket_number = f"R-{str(new_num).zfill(3)}"

        # Create ticket
        ticket = WaitingQueueTicket.objects.create(
            ticket_number=ticket_number,
            prefix='R',
            caja=assignment.caja,
            patient=patient,
            patient_name=patient_name if not patient else '',
            patient_cedula=patient_cedula if not patient else '',
            is_registered=is_registered,
            status='WAITING'
        )

        return JsonResponse({
            'success': True,
            'ticket': {
                'id': ticket.id,
                'ticket_number': ticket.ticket_number,
                'patient_name': patient_name or 'Paciente Nuevo',
                'is_registered': is_registered,
            }
        })

    return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)


@nurse_required
@require_POST
def api_ticket_call(request, pk):
    """Call a ticket (change status to CALLING)."""
    from ui.models import WaitingQueueTicket, CajaAssignment
    from django.utils import timezone

    today = timezone.now().date()

    # Verify user has active assignment
    assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).first()

    if not assignment:
        return JsonResponse({'success': False, 'error': 'No tiene caja asignada'}, status=400)

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, caja=assignment.caja, date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    if ticket.status not in ['WAITING', 'CALLING']:
        return JsonResponse({'success': False, 'error': 'Este ticket ya fue procesado'}, status=400)

    # Set any other calling ticket back to waiting
    WaitingQueueTicket.objects.filter(
        caja=assignment.caja,
        date=today,
        status='CALLING'
    ).exclude(pk=pk).update(status='WAITING', called_at=None)

    # Call this ticket
    ticket.status = 'CALLING'
    ticket.called_at = timezone.now()
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Llamando {ticket.ticket_number}',
        'ticket': {
            'id': ticket.id,
            'ticket_number': ticket.ticket_number,
            'status': ticket.status,
        }
    })


@nurse_required
@require_POST
def api_ticket_attend(request, pk):
    """Start attending a ticket (change status to ATTENDING)."""
    from ui.models import WaitingQueueTicket, CajaAssignment
    from django.utils import timezone

    today = timezone.now().date()

    assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).first()

    if not assignment:
        return JsonResponse({'success': False, 'error': 'No tiene caja asignada'}, status=400)

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, caja=assignment.caja, date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    if ticket.status not in ['WAITING', 'CALLING']:
        return JsonResponse({'success': False, 'error': 'Este ticket ya fue procesado'}, status=400)

    ticket.status = 'ATTENDING'
    ticket.attended_at = timezone.now()
    ticket.attended_by = request.user
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Atendiendo {ticket.ticket_number}',
        'ticket': {
            'id': ticket.id,
            'ticket_number': ticket.ticket_number,
            'status': ticket.status,
        }
    })


@nurse_required
@require_POST
def api_ticket_complete(request, pk):
    """Complete a ticket and optionally assign to a doctor."""
    import json
    from ui.models import WaitingQueueTicket, CajaAssignment
    from staff.models import Doctor
    from django.utils import timezone

    today = timezone.now().date()

    assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).first()

    if not assignment:
        return JsonResponse({'success': False, 'error': 'No tiene caja asignada'}, status=400)

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, caja=assignment.caja, date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    # Parse body for doctor assignment
    try:
        data = json.loads(request.body) if request.body else {}
    except json.JSONDecodeError:
        data = {}

    doctor_id = data.get('doctor_id')
    doctor_ticket = data.get('doctor_ticket', '')
    payment_method = data.get('payment_method', '')

    if doctor_id:
        try:
            doctor = Doctor.objects.get(id=doctor_id, is_active=True)
            # Verificar que el doctor está en turno y tiene consultorio activo
            from departments.models import DepartmentRoom, RoomType, DepartmentStaffShift, StaffShiftStatus
            from django.utils import timezone as tz
            now = tz.now()
            today_code = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'][now.weekday()]
            current_time = now.time()

            # Check explicit shift record
            on_shift = DepartmentStaffShift.objects.filter(
                staff=doctor,
                starts_at__date__lte=now.date(),
                ends_at__date__gte=now.date(),
            ).exclude(status=StaffShiftStatus.CANCELLED).exists()

            # Fallback: check job position regular schedule
            if not on_shift and doctor.job_position:
                jp = doctor.job_position
                if jp.work_days and jp.shift_start_time and jp.shift_end_time:
                    days = [d.strip() for d in jp.work_days.split(',') if d.strip()]
                    if today_code in days:
                        st, et = jp.shift_start_time, jp.shift_end_time
                        if et >= st:
                            on_shift = st <= current_time <= et
                        else:
                            on_shift = current_time >= st or current_time <= et

            has_room = DepartmentRoom.objects.filter(
                assigned_doctor=doctor,
                room_type=RoomType.CONSULT_ROOM,
                is_active=True
            ).exists()
            if not on_shift:
                return JsonResponse({
                    'success': False,
                    'error': f'El Dr. {doctor.full_name} no tiene turno activo en este momento.'
                }, status=400)
            if not has_room:
                return JsonResponse({
                    'success': False,
                    'error': f'El Dr. {doctor.full_name} no tiene consultorio asignado.'
                }, status=400)
            ticket.assigned_doctor = doctor
            ticket.doctor_ticket_number = doctor_ticket
        except Doctor.DoesNotExist:
            pass

    ticket.status = 'COMPLETED'
    ticket.completed_at = timezone.now()
    ticket.attended_by = request.user
    ticket.save()

    # ── Cobro automático de consulta al enviar al doctor ─────────────────────
    invoice_id = None
    invoice_number = None
    invoice_amount = None
    billing_error = None
    if ticket.patient and ticket.assigned_doctor:
        try:
            from billing.models import Charge, ChargeType, Invoice, InvoiceStatus
            from ui.models import ServiceCharge, ServiceCategory
            from appointments.models import Appointment, AppointmentStatus
            from departments.models import Department

            # Department: use the doctor's department
            dept = None
            if ticket.assigned_doctor.job_position:
                dept = ticket.assigned_doctor.job_position.department
            if not dept:
                dept = Department.objects.first()

            # Always create a NEW draft invoice for this visit
            # Check if patient's insurance is still valid
            patient_insurer = ticket.patient.insurer if hasattr(ticket.patient, 'insurer') else None
            if patient_insurer:
                from datetime import date as _date
                valid_until = ticket.patient.eps_valid_until
                if valid_until and valid_until < _date.today():
                    patient_insurer = None
                    billing_error = f"Seguro vencido el {valid_until.strftime('%d/%m/%Y')} — se factura sin descuento."
            invoice = Invoice.objects.create(
                patient=ticket.patient,
                department=dept,
                status=InvoiceStatus.DRAFT,
                insurer=patient_insurer,
            )
            invoice_id = invoice.id
            invoice_number = invoice.invoice_number

            consultation_service = ServiceCharge.objects.filter(
                category=ServiceCategory.CONSULTA, is_active=True
            ).first()

            if consultation_service:
                appt = Appointment.objects.filter(
                    patient=ticket.patient,
                    doctor=ticket.assigned_doctor,
                    status__in=[AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED,
                                AppointmentStatus.IN_PROGRESS, AppointmentStatus.ATTENDED]
                ).order_by('-start_at').first()
                unit_price = consultation_service.base_amount
                Charge.objects.create(
                    invoice=invoice,
                    patient=ticket.patient,
                    charge_type=ChargeType.SERVICE,
                    service=consultation_service,
                    quantity=1,
                    unit_price=unit_price,
                    subtotal=unit_price,
                    description=f"Consulta medica - Dr. {ticket.assigned_doctor.full_name}",
                    appointment=appt,
                    notes=f"Ticket #{ticket.ticket_number}"
                )
                invoice.recalculate_total()
                invoice.refresh_from_db()
                invoice_amount = str(invoice.amount)

            # Mark invoice as PAID immediately with the selected payment method
            invoice.status = InvoiceStatus.PAID
            invoice.paid_at = timezone.now()
            if payment_method:
                invoice.payment_method = payment_method
            invoice.save(update_fields=['status', 'paid_at', 'payment_method', 'updated_at'])
        except Exception as e:
            import traceback
            traceback.print_exc()
            billing_error = str(e)
    # ─────────────────────────────────────────────────────────────────────────

    # Update assignment counter
    assignment.patients_attended = (assignment.patients_attended or 0) + 1
    assignment.save()

    return JsonResponse({
        'success': True,
        'message': f'Ticket {ticket.ticket_number} completado',
        'invoice_id': invoice_id,
        'invoice_number': invoice_number,
        'invoice_amount': invoice_amount,
        'billing_error': billing_error,
        'ticket': {
            'id': ticket.id,
            'ticket_number': ticket.ticket_number,
            'status': ticket.status,
        }
    })


@nurse_required
@require_POST
@login_required(login_url="/")
@require_POST
def api_ticket_reassign(request, pk):
    """Devuelve un ticket COMPLETED (en sala de espera del doctor) a la cola de recepción."""
    from ui.models import WaitingQueueTicket
    import json

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    if ticket.status not in ['COMPLETED', 'DOCTOR_CALLING']:
        return JsonResponse({'success': False, 'error': 'Solo se pueden reasignar tickets en espera del doctor'}, status=400)

    ticket.assigned_doctor = None
    ticket.doctor_ticket_number = ''
    ticket.status = 'WAITING'
    ticket.completed_at = None
    ticket.save()

    return JsonResponse({'success': True, 'message': f'Ticket {ticket.ticket_number} devuelto a la cola de recepción'})


@nurse_required
@require_POST
def api_ticket_no_show(request, pk):
    """Mark a ticket as no-show."""
    from ui.models import WaitingQueueTicket, CajaAssignment
    from django.utils import timezone

    today = timezone.now().date()

    assignment = CajaAssignment.objects.filter(
        user=request.user,
        date=today,
        is_active=True
    ).first()

    if not assignment:
        return JsonResponse({'success': False, 'error': 'No tiene caja asignada'}, status=400)

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk, caja=assignment.caja, date=today)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    ticket.status = 'NO_SHOW'
    ticket.completed_at = timezone.now()
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Ticket {ticket.ticket_number} marcado como no presentado',
    })


@login_required(login_url="/")
def api_auto_mark_no_show(request):
    """
    Marca automáticamente como NO_SHOW las citas programadas donde el paciente
    no se presentó y ya pasaron 20 minutos desde la hora de inicio.
    Llamado desde la sala de espera y la vista de consultas del doctor.
    """
    from appointments.models import Appointment, AppointmentStatus
    from datetime import timedelta
    from django.utils import timezone as _tz

    now = _tz.now()
    cutoff = now - timedelta(minutes=20)

    qs = Appointment.objects.filter(
        start_at__lt=cutoff,
        status__in=[AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED, AppointmentStatus.LATE],
        start_at__date=now.date(),  # Solo citas de hoy
    ).select_related('patient', 'doctor__user')

    marked = []
    for appt in qs:
        appt.status = AppointmentStatus.NO_SHOW
        appt.save(update_fields=['status'])

        # Notificar al doctor
        if appt.doctor and appt.doctor.user:
            from ui.models import Notification, NotificationType
            Notification.objects.get_or_create(
                user=appt.doctor.user,
                title="Paciente No Asistió",
                message=(
                    f"{appt.patient.first_name} {appt.patient.last_name} "
                    f"no asistió a la cita de las "
                    f"{appt.start_at.strftime('%H:%M')}."
                ),
                defaults={
                    'notification_type': NotificationType.APPOINTMENT,
                    'icon': 'user-x',
                }
            )
        marked.append({
            'id': appt.id,
            'patient': f"{appt.patient.first_name} {appt.patient.last_name}",
            'time': appt.start_at.strftime('%H:%M'),
        })

    return JsonResponse({'success': True, 'marked': marked, 'count': len(marked)})


@csrf_exempt
@require_POST
def api_ticket_link_patient(request, pk):
    """Link a patient to a ticket after registration."""
    import json
    from ui.models import WaitingQueueTicket
    from patients.models import Patient

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    patient_id = data.get('patient_id')
    if not patient_id:
        return JsonResponse({'success': False, 'error': 'patient_id es requerido'}, status=400)

    try:
        ticket = WaitingQueueTicket.objects.get(pk=pk)
    except WaitingQueueTicket.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Ticket no encontrado'}, status=404)

    try:
        patient = Patient.objects.get(pk=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

    # Link patient to ticket
    ticket.patient = patient
    ticket.is_registered = True
    ticket.patient_name = ''
    ticket.patient_cedula = ''
    ticket.save()

    return JsonResponse({
        'success': True,
        'message': f'Paciente {patient.full_name} vinculado al ticket {ticket.ticket_number}',
    })


@require_POST
def api_clear_today_tickets(request):
    """Clear all tickets for today."""
    from ui.models import WaitingQueueTicket

    today = timezone.now().date()
    count, _ = WaitingQueueTicket.objects.filter(date=today).delete()

    return JsonResponse({
        'success': True,
        'count': count,
        'message': f'Se eliminaron {count} turnos de hoy.',
    })


@require_POST
def api_clear_consultorio_tickets(request):
    """Clear all consultorio tickets for today (prefix starts with 'C')."""
    from ui.models import WaitingQueueTicket

    today = timezone.now().date()
    count, _ = WaitingQueueTicket.objects.filter(
        date=today,
        prefix__startswith='C'
    ).delete()

    return JsonResponse({
        'success': True,
        'count': count,
        'message': f'Se eliminaron {count} turnos de consultorios de hoy.',
    })


@require_POST
def api_clear_all_tickets(request):
    """Clear ALL tickets for today (consultorios + pharmacy + lab + imaging)."""
    from ui.models import WaitingQueueTicket, PharmacyTicket

    today = timezone.now().date()

    # Clear consultorio tickets
    consult_count, _ = WaitingQueueTicket.objects.filter(date=today).delete()

    # Clear pharmacy tickets
    pharmacy_count, _ = PharmacyTicket.objects.filter(date=today).delete()

    total = consult_count + pharmacy_count

    return JsonResponse({
        'success': True,
        'count': total,
        'consult_count': consult_count,
        'pharmacy_count': pharmacy_count,
        'message': f'Se eliminaron {total} turnos de hoy ({consult_count} consultorios, {pharmacy_count} farmacia).',
    })


@nurse_required
def api_patient_check_appointment(request):
    """
    Check if a patient has an appointment for today.
    Returns appointment info if exists.
    Also checks for pending lab/imaging orders.
    """
    from appointments.models import Appointment, AppointmentStatus
    from patients.models import Patient
    from ui.models import LabOrder, LabOrderStatus, ExamCategory
    from django.utils import timezone

    cedula = request.GET.get('cedula', '').strip()
    patient_id = request.GET.get('patient_id', '').strip()

    if not cedula and not patient_id:
        return JsonResponse({'success': False, 'error': 'Se requiere cedula o patient_id'}, status=400)

    today = timezone.now().date()
    now = timezone.now()

    # Find the patient
    patient = None
    if patient_id:
        try:
            patient = Patient.objects.get(pk=patient_id)
        except Patient.DoesNotExist:
            pass
    elif cedula:
        try:
            patient = Patient.objects.get(cedula=cedula)
        except Patient.DoesNotExist:
            pass

    if not patient:
        return JsonResponse({
            'success': True,
            'has_appointment': False,
            'patient_found': False,
            'message': 'Paciente no encontrado en el sistema'
        })

    # Check for today's appointments (PENDING or CONFIRMED)
    appointment = Appointment.objects.filter(
        patient=patient,
        start_at__date=today,
        status__in=[AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED]
    ).select_related('doctor__user').order_by('start_at').first()

    # Check for pending lab orders
    has_lab_orders = LabOrder.objects.filter(
        patient=patient,
        status=LabOrderStatus.PENDING,
        category=ExamCategory.LABORATORIO
    ).exists()

    # Check for pending imaging orders
    has_imaging_orders = LabOrder.objects.filter(
        patient=patient,
        status=LabOrderStatus.PENDING,
        category=ExamCategory.IMAGENES
    ).exists()

    base_response = {
        'success': True,
        'patient_found': True,
        'patient': {
            'id': patient.id,
            'name': patient.full_name,
            'cedula': patient.cedula,
        },
        'has_lab_orders': has_lab_orders,
        'has_imaging_orders': has_imaging_orders,
    }

    if appointment:
        base_response.update({
            'has_appointment': True,
            'appointment': {
                'id': appointment.id,
                'type': appointment.get_appointment_type_display(),
                'start_at': appointment.start_at.strftime('%H:%M'),
                'end_at': appointment.end_at.strftime('%H:%M'),
                'status': appointment.status,
                'reason': appointment.reason,
                'doctor': {
                    'id': appointment.doctor.id,
                    'name': f"Dr. {appointment.doctor.user.first_name} {appointment.doctor.user.last_name}",
                    'specialty': appointment.doctor.specialty or 'Medicina General',
                }
            }
        })
    else:
        base_response.update({
            'has_appointment': False,
            'message': 'No tiene cita programada para hoy'
        })

    return JsonResponse(base_response)


@nurse_required
def api_doctors_available(request):
    """
    Get available doctors with their current workload.
    Filters by department/specialty if provided.
    """
    from staff.models import MedicalStaff, StaffType
    from appointments.models import Appointment, AppointmentStatus
    from ui.models import WaitingQueueTicket
    from departments.models import Department, DepartmentRoom, RoomType
    from django.db.models import Count, Q
    from django.utils import timezone

    try:
        today = timezone.now().date()
        now = timezone.now()

        department_id = request.GET.get('department_id')
        specialty = request.GET.get('specialty', '').strip()

        from departments.models import DepartmentStaffShift, StaffShiftStatus
        today_code = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'][now.weekday()]
        current_time = now.time()

        # Staff IDs with explicit shift record covering today
        ids_explicit_shift = set(DepartmentStaffShift.objects.filter(
            starts_at__date__lte=today,
            ends_at__date__gte=today,
        ).exclude(status=StaffShiftStatus.CANCELLED).values_list('staff_id', flat=True))

        # All doctors with consultorio assigned
        consultorios = DepartmentRoom.objects.filter(
            room_type=RoomType.CONSULT_ROOM,
            is_active=True,
            assigned_doctor__isnull=False,
        ).select_related('assigned_doctor__job_position')

        consultorio_by_doctor = {}
        doctor_ids_with_room = []
        for cons in consultorios:
            consultorio_by_doctor[cons.assigned_doctor_id] = {
                'id': cons.id,
                'name': cons.name,
                'number': cons.room_number or str(cons.id),
            }
            doctor_ids_with_room.append(cons.assigned_doctor_id)

        # Active doctors with consultorio, filtered by on-shift check
        doctors_qs = MedicalStaff.objects.filter(
            is_active=True,
            user__is_active=True,
            staff_type=StaffType.DOCTOR,
            id__in=doctor_ids_with_room
        ).select_related('user', 'job_position', 'job_position__department')

        # Helper: is a doctor on shift right now?
        def _on_shift(doc):
            if doc.id in ids_explicit_shift:
                return True
            jp = doc.job_position
            if jp and jp.work_days and jp.shift_start_time and jp.shift_end_time:
                days = [d.strip() for d in jp.work_days.split(',') if d.strip()]
                if today_code in days:
                    st, et = jp.shift_start_time, jp.shift_end_time
                    if et >= st:
                        return st <= current_time <= et
                    else:  # overnight shift
                        return current_time >= st or current_time <= et
            return False

        # Filter by department if provided (through job_position)
        if department_id:
            doctors_qs = doctors_qs.filter(job_position__department_id=department_id)

        # Filter by specialty (case-insensitive contains)
        if specialty:
            doctors_qs = doctors_qs.filter(specialty__icontains=specialty)

        # Get appointments for today (to check availability)
        doctor_appointments = Appointment.objects.filter(
            start_at__date=today,
            status__in=[AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED]
        ).values('doctor_id').annotate(
            appointments_count=Count('id')
        )
        appointments_by_doctor = {
            item['doctor_id']: item['appointments_count']
            for item in doctor_appointments
        }

        # Get patients in queue per doctor
        doctor_queue = WaitingQueueTicket.objects.filter(
            date=today,
            status__in=['WAITING', 'CALLING', 'ATTENDING'],
            assigned_doctor__isnull=False
        ).values('assigned_doctor_id').annotate(
            queue_count=Count('id')
        )
        queue_by_doctor = {
            item['assigned_doctor_id']: item['queue_count']
            for item in doctor_queue
        }

        # Get patients completed today per doctor
        doctor_completed = WaitingQueueTicket.objects.filter(
            date=today,
            status='COMPLETED',
            assigned_doctor__isnull=False
        ).values('assigned_doctor_id').annotate(
            completed_count=Count('id')
        )
        completed_by_doctor = {
            item['assigned_doctor_id']: item['completed_count']
            for item in doctor_completed
        }

        doctors_data = []
        for doc in doctors_qs:
            if not _on_shift(doc):
                continue
            appointments_today = appointments_by_doctor.get(doc.id, 0)
            queue_count = queue_by_doctor.get(doc.id, 0)
            completed_today = completed_by_doctor.get(doc.id, 0)

            # Calculate availability score (lower is better/more available)
            # Priority: queue_count (waiting patients) > appointments > completed
            availability_score = (queue_count * 10) + (appointments_today * 2) + completed_today

            # Get department from job_position
            department_name = None
            dept_id = None
            if doc.job_position and doc.job_position.department:
                department_name = doc.job_position.department.name
                dept_id = doc.job_position.department.id

            # Get consultorio info
            consultorio_info = consultorio_by_doctor.get(doc.id)
            consultorio_number = consultorio_info['number'] if consultorio_info else None
            consultorio_name = consultorio_info['name'] if consultorio_info else None

            doctors_data.append({
                'id': doc.id,
                'name': f"Dr. {doc.user.first_name} {doc.user.last_name}",
                'specialty': doc.specialty or 'Medicina General',
                'department': department_name,
                'department_id': dept_id,
                'consultorio_number': consultorio_number,
                'consultorio_name': consultorio_name,
                'appointments_today': appointments_today,
                'patients_in_queue': queue_count,
                'patients_completed': completed_today,
                'availability_score': availability_score,
                'is_available': queue_count < 5,  # Consider available if less than 5 in queue
            })

        # Sort by availability score (most available first)
        doctors_data.sort(key=lambda x: x['availability_score'])

        # Get unique specialties for filter
        specialties = MedicalStaff.objects.filter(
            is_active=True,
            specialty__isnull=False
        ).exclude(specialty='').values_list('specialty', flat=True).distinct()

        # Get departments for filter
        departments = Department.objects.filter(is_active=True).values('id', 'name')

        return JsonResponse({
            'success': True,
            'doctors': doctors_data,
            'filters': {
                'specialties': list(set(specialties)),
                'departments': list(departments),
            },
            'summary': {
                'total_doctors': len(doctors_data),
                'available': sum(1 for d in doctors_data if d['is_available']),
                'busy': sum(1 for d in doctors_data if not d['is_available']),
            }
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JsonResponse({
            'success': False,
            'error': f'Error al cargar doctores: {str(e)}'
        }, status=500)


@nurse_required
def api_next_consultorio_ticket(request):
    """
    Get next ticket number for a consultorio.
    The ticket number is sequential based on how many patients have been
    assigned to that consultorio today.
    """
    from ui.models import WaitingQueueTicket
    from django.utils import timezone

    consultorio_number = request.GET.get('consultorio_number', '')

    if not consultorio_number:
        return JsonResponse({'success': False, 'error': 'Falta numero de consultorio'}, status=400)

    today = timezone.now().date()

    # Count tickets assigned to this consultorio today (using prefix C + consultorio number)
    prefix = f"C{consultorio_number}"

    last_ticket = WaitingQueueTicket.objects.filter(
        date=today,
        prefix=prefix
    ).order_by("-ticket_number").first()

    if last_ticket:
        try:
            last_num = int(last_ticket.ticket_number)
            next_num = str(last_num + 1).zfill(3)
        except ValueError:
            next_num = "001"
    else:
        next_num = "001"

    return JsonResponse({
        'success': True,
        'ticket_number': next_num,
        'full_ticket': f"{prefix}-{next_num}",
        'prefix': prefix
    })


# ============================================================================
# KIOSK & TV DISPLAY API
# ============================================================================

@ensure_csrf_cookie
def api_kiosk_queue_info(request):
    """Get current queue information for kiosk display."""
    from ui.models import Caja, CajaAssignment, WaitingQueueTicket

    today = timezone.now().date()

    waiting_count = WaitingQueueTicket.objects.filter(
        date=today,
        status__in=['WAITING', 'CALLING']
    ).count()

    cajas_open = CajaAssignment.objects.filter(
        date=today,
        is_active=True
    ).count()

    if cajas_open > 0:
        wait_minutes = (waiting_count * 5) // cajas_open
    else:
        wait_minutes = waiting_count * 5

    return JsonResponse({
        'success': True,
        'waiting_count': waiting_count,
        'cajas_open': cajas_open or 1,
        'wait_time': wait_minutes,
    })


@csrf_exempt
def api_kiosk_departments(request):
    """Get available departments for kiosk ticket selection."""
    from departments.models import Department

    departments = Department.objects.filter(is_active=True).order_by('name')

    return JsonResponse({
        'success': True,
        'departments': [
            {
                'id': dept.id,
                'name': dept.name,
                'prefix': dept.name[0].upper() if dept.name else 'R',
            }
            for dept in departments
        ]
    })


@csrf_exempt
@require_POST
def api_kiosk_create_ticket(request):
    """Create a new ticket from kiosk."""
    import json
    import traceback
    from ui.models import Caja, CajaAssignment, WaitingQueueTicket
    from patients.models import Patient
    from departments.models import Department

    today = timezone.now().date()

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    cedula = data.get('cedula', '').strip()
    department_id = data.get('department_id')
    for_appointment = data.get('for_appointment', False)
    appointment_id = data.get('appointment_id')

    if not cedula or len(cedula) < 6:
        return JsonResponse({'success': False, 'error': 'Cedula invalida'}, status=400)

    try:
        # If for appointment, try to find reception department
        if for_appointment and not department_id:
            reception_dept = Department.objects.filter(
                Q(name__icontains='recep') | Q(name__icontains='admis'),
                is_active=True
            ).first()
            if reception_dept:
                department_id = reception_dept.id

        # Check for existing ticket today with same cedula
        existing_ticket = WaitingQueueTicket.objects.filter(
            date=today,
            status__in=['WAITING', 'CALLING', 'ATTENDING']
        ).filter(
            Q(patient__identity_document=cedula) | Q(patient_cedula=cedula)
        ).first()

        if existing_ticket:
            return JsonResponse({
                'success': False,
                'error': 'Ya tiene un turno activo',
                'ticket': {
                    'ticket_number': existing_ticket.ticket_number,
                    'caja_number': existing_ticket.caja.number if existing_ticket.caja else None,
                    'caja_name': existing_ticket.caja.name if existing_ticket.caja else None,
                }
            }, status=400)

        # Try to find existing patient
        patient = None
        patient_name = ''
        is_registered = False
        try:
            patient = Patient.objects.get(identity_document=cedula)
            is_registered = True
            patient_name = patient.full_name
        except Patient.DoesNotExist:
            patient_name = f'Cedula: {cedula}'

        # Get department info for prefix
        prefix = 'R'
        selected_department = None
        if department_id:
            try:
                selected_department = Department.objects.get(id=department_id, is_active=True)
                prefix = selected_department.name[0].upper() if selected_department.name else 'R'
            except Department.DoesNotExist:
                pass

        # Find an available caja (round-robin based on ticket count)
        # Filter by department if specified
        active_cajas = CajaAssignment.objects.filter(
            date=today,
            is_active=True
        ).select_related('caja', 'caja__department')

        if selected_department:
            # Filter to cajas in the selected department
            active_cajas = active_cajas.filter(caja__department=selected_department)

        if not active_cajas.exists():
            # No hay personal asignado a las cajas - no se puede dar turno
            return JsonResponse({
                'success': False,
                'error': 'No hay personal disponible en este momento. Por favor intente mas tarde o acerquese a recepcion.'
            }, status=400)
        else:
            # Find caja with least tickets today
            caja_counts = {}
            for assignment in active_cajas:
                count = WaitingQueueTicket.objects.filter(
                    caja=assignment.caja,
                    date=today,
                    status__in=['WAITING', 'CALLING']
                ).count()
                caja_counts[assignment.caja] = count

            # Get caja with minimum tickets
            caja = min(caja_counts, key=caja_counts.get)

        # Get prefix from selected department or caja's department
        if not selected_department and caja.department:
            dept_name = caja.department.name.strip()
            if dept_name:
                prefix = dept_name[0].upper()

        # Generate ticket number
        last_ticket = WaitingQueueTicket.objects.filter(
            date=today,
            prefix=prefix
        ).order_by('-id').first()

        if last_ticket:
            try:
                last_num = int(last_ticket.ticket_number.replace(f'{prefix}-', ''))
                new_num = last_num + 1
            except ValueError:
                new_num = 1
        else:
            new_num = 1

        ticket_number = f"{prefix}-{str(new_num).zfill(3)}"

        # Prepare notes for appointment if applicable
        ticket_notes = ''
        if for_appointment and appointment_id:
            from appointments.models import Appointment
            try:
                appt = Appointment.objects.select_related('doctor__user').get(id=appointment_id)
                doctor_name = f"Dr. {appt.doctor.user.first_name} {appt.doctor.user.last_name}" if appt.doctor and appt.doctor.user else "Doctor"
                ticket_notes = f"CITA PROGRAMADA - {doctor_name} a las {appt.start_at.strftime('%H:%M')}"
            except Appointment.DoesNotExist:
                pass

        # Create ticket
        ticket = WaitingQueueTicket.objects.create(
            ticket_number=ticket_number,
            prefix=prefix,
            caja=caja,
            patient=patient,
            patient_name=patient_name if not patient else '',
            patient_cedula=cedula if not patient else '',
            is_registered=is_registered,
            status='WAITING',
            notes=ticket_notes
        )

        # Determine destination - show caja name/number with department
        caja_display = caja.name if caja.name else f'Caja {caja.number}'
        if caja.department:
            destination_name = f'{caja_display} - {caja.department.name}'
        else:
            destination_name = caja_display

        return JsonResponse({
            'success': True,
            'ticket': {
                'id': ticket.id,
                'ticket_number': ticket.ticket_number,
                'patient_name': patient_name,
                'is_registered': is_registered,
                'caja_number': caja.number,
                'caja_name': destination_name,
            }
        })
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error creating kiosk ticket: {str(e)}\n{traceback.format_exc()}")
        return JsonResponse({
            'success': False,
            'error': 'Error interno del servidor. Por favor intente nuevamente o acerquese a recepcion.'
        }, status=500)


@csrf_exempt
def api_kiosk_patient_search(request):
    """Public endpoint to search patient by cedula for kiosk (no auth required)."""
    from patients.models import Patient

    cedula = request.GET.get('cedula', '').strip()
    if not cedula or len(cedula) < 6:
        return JsonResponse({'patients': []})

    # Search for patient by exact cedula match
    patients = Patient.objects.filter(
        is_active=True,
        identity_document=cedula
    )[:1]

    results = []
    for p in patients:
        results.append({
            'id': p.id,
            'first_name': p.first_name,
            'last_name': p.last_name,
            'cedula': p.identity_document,
        })

    return JsonResponse({'patients': results})


@csrf_exempt
def api_kiosk_check_lab_orders(request):
    """Check pending lab/imaging orders, prescriptions AND appointments for a patient by cedula."""
    from ui.models import LabOrder, ExamCategory, Prescription, PharmacyTicket, PharmacyTicketStatus
    from patients.models import Patient
    from appointments.models import Appointment, AppointmentStatus
    from datetime import datetime, timedelta

    cedula = request.GET.get('cedula', '').strip()
    category = request.GET.get('category', '').upper()  # LABORATORIO or IMAGENES

    if not cedula or len(cedula) < 6:
        return JsonResponse({'success': False, 'error': 'Cedula invalida'}, status=400)

    # Find patient
    try:
        patient = Patient.objects.get(identity_document=cedula)
    except Patient.DoesNotExist:
        return JsonResponse({
            'success': True,
            'patient_found': False,
            'orders': [],
            'has_appointment_today': False,
            'message': 'Paciente no encontrado en el sistema'
        })

    # Check for appointments today
    today = timezone.now().date()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())

    appointment_today = Appointment.objects.filter(
        patient=patient,
        start_at__date=today,
        status__in=[AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED]
    ).select_related('doctor__user').order_by('start_at').first()

    appointment_info = None
    if appointment_today:
        appointment_info = {
            'id': appointment_today.id,
            'doctor_name': f"Dr. {appointment_today.doctor.user.first_name} {appointment_today.doctor.user.last_name}" if appointment_today.doctor and appointment_today.doctor.user else "Doctor",
            'time': appointment_today.start_at.strftime('%H:%M'),
            'reason': appointment_today.reason or 'Consulta',
            'status': appointment_today.status,
        }

    # Get pending orders for this patient
    orders_qs = LabOrder.objects.filter(
        patient=patient,
        status__in=['PENDING', 'IN_PROGRESS']
    ).select_related('exam')

    if category in ['LABORATORIO', 'IMAGENES']:
        orders_qs = orders_qs.filter(category=category)

    orders = []
    for order in orders_qs:
        orders.append({
            'id': order.id,
            'order_number': order.order_number,
            'exam_name': order.exam.name if order.exam else 'Examen',
            'category': order.category,
            'status': order.status,
            'created_at': order.created_at.strftime('%d/%m/%Y %H:%M') if order.created_at else None,
        })

    # Check for pending prescriptions (pharmacy)
    # Get prescriptions that are active and don't have an active pharmacy ticket today
    today = timezone.now().date()
    active_ticket_rx_ids = PharmacyTicket.objects.filter(
        patient=patient,
        date=today,
        status__in=[PharmacyTicketStatus.WAITING, PharmacyTicketStatus.CALLING, PharmacyTicketStatus.ATTENDING]
    ).values_list('prescription_id', flat=True)

    pending_prescriptions = Prescription.objects.filter(
        patient=patient,
        is_active=True
    ).exclude(
        id__in=active_ticket_rx_ids
    ).select_related('doctor__user')

    prescriptions = []
    for rx in pending_prescriptions:
        prescriptions.append({
            'id': rx.id,
            'prescription_number': rx.prescription_number,
            'doctor_name': f"Dr. {rx.doctor.user.first_name} {rx.doctor.user.last_name}" if rx.doctor and rx.doctor.user else "Doctor",
            'is_active': rx.is_active,
            'created_at': rx.date.strftime('%d/%m/%Y') if rx.date else None,
        })

    return JsonResponse({
        'success': True,
        'patient_found': True,
        'patient': {
            'id': patient.id,
            'name': patient.full_name,
            'cedula': patient.identity_document,
        },
        'orders': orders,
        'has_lab_orders': any(o['category'] == 'LABORATORIO' for o in orders),
        'has_imaging_orders': any(o['category'] == 'IMAGENES' for o in orders),
        'has_pharmacy_orders': len(prescriptions) > 0,
        'prescriptions': prescriptions,
        'has_appointment_today': appointment_info is not None,
        'appointment': appointment_info,
    })


@csrf_exempt
@require_POST
def api_kiosk_create_lab_ticket(request):
    """Create a ticket for lab or imaging services."""
    import json
    from ui.models import Caja, CajaAssignment, WaitingQueueTicket, LabOrder
    from patients.models import Patient
    from departments.models import Department

    today = timezone.now().date()

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    cedula = data.get('cedula', '').strip()
    category = data.get('category', '').upper()  # LABORATORIO or IMAGENES

    if not cedula or len(cedula) < 6:
        return JsonResponse({'success': False, 'error': 'Cedula invalida'}, status=400)

    if category not in ['LABORATORIO', 'IMAGENES']:
        return JsonResponse({'success': False, 'error': 'Categoria invalida'}, status=400)

    # Set prefix based on category
    prefix = 'L' if category == 'LABORATORIO' else 'I'
    dept_code = 'laboratorio' if category == 'LABORATORIO' else 'imagenes'

    # Check for existing ticket today
    existing_ticket = WaitingQueueTicket.objects.filter(
        date=today,
        prefix=prefix,
        status__in=['WAITING', 'CALLING', 'ATTENDING']
    ).filter(
        Q(patient__identity_document=cedula) | Q(patient_cedula=cedula)
    ).first()

    if existing_ticket:
        return JsonResponse({
            'success': False,
            'error': f'Ya tiene un turno activo de {category.lower()}',
            'ticket': {
                'ticket_number': existing_ticket.ticket_number,
                'caja_name': existing_ticket.caja.name if existing_ticket.caja else dept_code.capitalize(),
            }
        }, status=400)

    # Find patient
    patient = None
    patient_name = ''
    is_registered = False
    try:
        patient = Patient.objects.get(identity_document=cedula)
        is_registered = True
        patient_name = patient.full_name
    except Patient.DoesNotExist:
        return JsonResponse({
            'success': False,
            'error': 'Debe estar registrado para solicitar turno de laboratorio/imagenes'
        }, status=400)

    # Check if patient has pending orders
    has_orders = LabOrder.objects.filter(
        patient=patient,
        category=category,
        status__in=['PENDING', 'IN_PROGRESS']
    ).exists()

    if not has_orders:
        return JsonResponse({
            'success': False,
            'error': f'No tiene ordenes pendientes de {category.lower()}'
        }, status=400)

    # Check for active technologists for this service type
    from staff.models import MedicalStaff, StaffType

    # Keywords to identify lab vs imaging technologists
    lab_keywords = ['laboratorio', 'lab', 'bacterio', 'microbio', 'hematolog', 'quimica', 'parasitolog']
    imaging_keywords = ['imagen', 'radiolog', 'rayos', 'tomograf', 'ecograf', 'resonancia', 'mamograf']

    keywords = lab_keywords if category == 'LABORATORIO' else imaging_keywords

    # Build query to find technologists for this service
    tech_query = Q()
    for kw in keywords:
        tech_query |= Q(specialty__icontains=kw) | Q(job_title__icontains=kw)

    has_technologists = MedicalStaff.objects.filter(
        is_active=True,
        staff_type=StaffType.TECHNICIAN
    ).filter(tech_query).exists()

    if not has_technologists:
        return JsonResponse({
            'success': False,
            'error': f'No hay tecnologos disponibles para {category.lower()}. Por favor intente mas tarde.'
        }, status=400)

    # Find department for lab/imaging (optional)
    selected_department = Department.objects.filter(
        code__icontains=dept_code,
        is_active=True
    ).first()

    # Try to find an available caja in the department (optional)
    caja = None
    if selected_department:
        active_cajas = CajaAssignment.objects.filter(
            date=today,
            is_active=True,
            caja__department=selected_department
        ).select_related('caja')

        if active_cajas.exists():
            # Get caja with minimum tickets
            caja_counts = {}
            for assignment in active_cajas:
                count = WaitingQueueTicket.objects.filter(
                    caja=assignment.caja,
                    date=today,
                    status__in=['WAITING', 'CALLING']
                ).count()
                caja_counts[assignment.caja] = count
            caja = min(caja_counts, key=caja_counts.get)

    # Generate ticket number with L- or I- prefix
    last_ticket = WaitingQueueTicket.objects.filter(
        date=today,
        prefix=prefix
    ).order_by('-id').first()

    if last_ticket:
        try:
            last_num = int(last_ticket.ticket_number.replace(f'{prefix}-', ''))
            new_num = last_num + 1
        except ValueError:
            new_num = 1
    else:
        new_num = 1

    ticket_number = f"{prefix}-{str(new_num).zfill(3)}"

    # Create ticket
    ticket = WaitingQueueTicket.objects.create(
        ticket_number=ticket_number,
        prefix=prefix,
        caja=caja,
        patient=patient,
        patient_name='',
        patient_cedula='',
        is_registered=True,
        status='WAITING'
    )

    # Determine destination
    category_name = 'Laboratorio' if category == 'LABORATORIO' else 'Imagenes Diagnosticas'
    destination_name = f'{category_name}'
    if selected_department:
        destination_name = selected_department.name

    return JsonResponse({
        'success': True,
        'ticket': {
            'id': ticket.id,
            'ticket_number': ticket.ticket_number,
            'patient_name': patient_name,
            'is_registered': True,
            'caja_name': destination_name,
            'category': category,
        }
    })


@csrf_exempt
@require_POST
def api_kiosk_create_pharmacy_ticket(request):
    """Create a pharmacy ticket from kiosk for prescription pickup."""
    import json
    from ui.models import Prescription, PharmacyTicket, PharmacyTicketStatus
    from patients.models import Patient

    today = timezone.now().date()

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

    cedula = data.get('cedula', '').strip()

    if not cedula or len(cedula) < 6:
        return JsonResponse({'success': False, 'error': 'Cedula invalida'}, status=400)

    # Find patient
    try:
        patient = Patient.objects.get(identity_document=cedula)
    except Patient.DoesNotExist:
        return JsonResponse({
            'success': False,
            'error': 'Paciente no encontrado. Debe estar registrado.'
        }, status=400)

    # Check for existing active pharmacy ticket today
    existing_ticket = PharmacyTicket.objects.filter(
        patient=patient,
        date=today,
        status__in=[PharmacyTicketStatus.WAITING, PharmacyTicketStatus.CALLING, PharmacyTicketStatus.ATTENDING]
    ).first()

    if existing_ticket:
        return JsonResponse({
            'success': False,
            'error': 'Ya tiene un turno activo de farmacia',
            'ticket': {
                'ticket_number': existing_ticket.ticket_number,
                'caja_name': 'Farmacia',
            }
        }, status=400)

    # Get active prescriptions that don't have an active pharmacy ticket today
    active_ticket_rx_ids = PharmacyTicket.objects.filter(
        patient=patient,
        date=today,
        status__in=[PharmacyTicketStatus.WAITING, PharmacyTicketStatus.CALLING, PharmacyTicketStatus.ATTENDING]
    ).values_list('prescription_id', flat=True)

    pending_prescription = Prescription.objects.filter(
        patient=patient,
        is_active=True
    ).exclude(
        id__in=active_ticket_rx_ids
    ).order_by('date').first()

    if not pending_prescription:
        return JsonResponse({
            'success': False,
            'error': 'No tiene recetas pendientes de despacho'
        }, status=400)

    # Generate ticket number with F- prefix for Farmacia
    last_ticket = PharmacyTicket.objects.filter(date=today).order_by('-id').first()

    if last_ticket:
        try:
            last_num = int(last_ticket.ticket_number.replace('F-', ''))
            new_num = last_num + 1
        except ValueError:
            new_num = 1
    else:
        new_num = 1

    ticket_number = f"F-{str(new_num).zfill(3)}"

    # Create pharmacy ticket
    ticket = PharmacyTicket.objects.create(
        ticket_number=ticket_number,
        patient=patient,
        prescription=pending_prescription,
        status=PharmacyTicketStatus.WAITING
    )

    return JsonResponse({
        'success': True,
        'ticket': {
            'id': ticket.id,
            'ticket_number': ticket.ticket_number,
            'patient_name': patient.full_name,
            'caja_name': 'Farmacia',
            'prescription_code': pending_prescription.prescription_number,
        }
    })


def api_tv_current_ticket(request):
    """Get currently called tickets for TV display."""
    from ui.models import Caja, CajaAssignment, WaitingQueueTicket
    from departments.models import DepartmentRoom, RoomType

    today = timezone.now().date()

    # Get all tickets that are currently being called at CAJA/RECEPTION
    calling_tickets = WaitingQueueTicket.objects.filter(
        date=today,
        status='CALLING'
    ).select_related('caja', 'caja__department', 'patient').order_by('-called_at')[:5]

    # Get all tickets where DOCTOR is calling
    doctor_calling_tickets = WaitingQueueTicket.objects.filter(
        date=today,
        status='DOCTOR_CALLING'
    ).select_related('assigned_doctor', 'assigned_doctor__user', 'patient').order_by('-doctor_called_at')[:5]

    # Get consultorio info for doctors
    consultorio_by_doctor = {}
    consultorios = DepartmentRoom.objects.filter(
        room_type=RoomType.CONSULT_ROOM,
        is_active=True,
        assigned_doctor__isnull=False
    ).select_related('assigned_doctor')
    for cons in consultorios:
        consultorio_by_doctor[cons.assigned_doctor_id] = {
            'id': cons.id,
            'name': cons.name,
            'number': cons.room_number or str(cons.id),
        }

    # Get recently completed tickets for history
    recent_tickets = WaitingQueueTicket.objects.filter(
        date=today,
        status__in=['ATTENDING', 'COMPLETED']
    ).select_related('caja').order_by('-called_at')[:3]

    calling_list = []
    for t in calling_tickets:
        patient_name = ''
        if t.patient:
            patient_name = t.patient.full_name
        elif t.patient_name:
            patient_name = t.patient_name

        # Show caja name/number with department
        caja_name = None
        if t.caja:
            caja_display = t.caja.name if t.caja.name else f'Caja {t.caja.number}'
            if t.caja.department:
                caja_name = f'{caja_display} - {t.caja.department.name}'
            else:
                caja_name = caja_display

        calling_list.append({
            'ticket_number': t.ticket_number,
            'caja_number': t.caja.number if t.caja else None,
            'caja_name': caja_name,
            'patient_name': patient_name,
            'called_at': t.called_at.strftime('%H:%M') if t.called_at else None,
            'called_at_ts': t.called_at.isoformat() if t.called_at else None,  # Full timestamp for recall detection
        })

    # Doctor calling list
    doctor_calling_list = []
    for t in doctor_calling_tickets:
        patient_name = ''
        if t.patient:
            patient_name = t.patient.full_name
        elif t.patient_name:
            patient_name = t.patient_name

        doctor_name = ''
        consultorio_info = None
        if t.assigned_doctor:
            doctor_name = f"Dr. {t.assigned_doctor.user.first_name} {t.assigned_doctor.user.last_name}"
            consultorio_info = consultorio_by_doctor.get(t.assigned_doctor.id)

        consultorio_display = 'Consultorio'
        if consultorio_info:
            # Use name and number: "Consultorio medico 1"
            name = consultorio_info['name']
            number = consultorio_info['number']
            if name and number:
                consultorio_display = f"{name} {number}"
            elif name:
                consultorio_display = name
            else:
                consultorio_display = f"Consultorio {number}"

        doctor_calling_list.append({
            'ticket_number': t.doctor_ticket_number or t.ticket_number,
            'doctor_name': doctor_name,
            'consultorio': consultorio_display,
            'consultorio_name': consultorio_info['name'] if consultorio_info else None,
            'consultorio_id': consultorio_info['id'] if consultorio_info else None,
            'consultorio_number': consultorio_info['number'] if consultorio_info else None,
            'patient_name': patient_name,
            'called_at': t.doctor_called_at.strftime('%H:%M') if t.doctor_called_at else None,
            'called_at_ts': t.doctor_called_at.isoformat() if t.doctor_called_at else None,  # Full timestamp for recall detection
        })

    recent_list = []
    for t in recent_tickets:
        recent_list.append({
            'ticket_number': t.ticket_number,
            'caja_number': t.caja.number if t.caja else None,
            'status': t.status,
        })

    # Queue stats
    waiting_count = WaitingQueueTicket.objects.filter(
        date=today,
        status='WAITING'
    ).count()

    # Doctor queue stats
    doctor_waiting_count = WaitingQueueTicket.objects.filter(
        date=today,
        status='COMPLETED',  # Completed at reception, waiting for doctor
        assigned_doctor__isnull=False
    ).count()

    # =====================================================================
    # TECHNICIAN TICKETS (Pharmacy only for now - Lab/Imaging models TBD)
    # =====================================================================
    from ui.models import PharmacyTicket, PharmacyTicketStatus

    tech_calling_list = []

    # Pharmacy calling tickets
    pharmacy_calling = PharmacyTicket.objects.filter(
        date=today,
        status=PharmacyTicketStatus.CALLING
    ).select_related('patient', 'assigned_room', 'attended_by').order_by('-called_at')[:5]

    for t in pharmacy_calling:
        patient_name = t.patient.full_name if t.patient else ''
        area_name = t.assigned_room.name if t.assigned_room else 'Farmacia'
        tech_calling_list.append({
            'ticket_number': f'F-{t.ticket_number}',
            'area_type': 'PHARMACY',
            'area_name': area_name,
            'area_id': t.assigned_room.id if t.assigned_room else None,
            'area_number': t.assigned_room.room_number if t.assigned_room else None,
            'patient_name': patient_name,
            'called_at': t.called_at.strftime('%H:%M') if t.called_at else None,
            'called_at_ts': t.called_at.isoformat() if t.called_at else None,
        })

    # Tech waiting counts (only pharmacy for now)
    pharmacy_waiting_count = PharmacyTicket.objects.filter(
        date=today, status=PharmacyTicketStatus.WAITING
    ).count()
    lab_waiting_count = 0  # TODO: implement LabTicket model
    imaging_waiting_count = 0  # TODO: implement ImagingTicket model
    tech_waiting_count = pharmacy_waiting_count + lab_waiting_count + imaging_waiting_count

    return JsonResponse({
        'success': True,
        'calling': calling_list,
        'doctor_calling': doctor_calling_list,
        'tech_calling': tech_calling_list,
        'recent': recent_list,
        'waiting_count': waiting_count,
        'doctor_waiting_count': doctor_waiting_count,
        'tech_waiting_count': tech_waiting_count,
        'pharmacy_waiting_count': pharmacy_waiting_count,
        'lab_waiting_count': lab_waiting_count,
        'imaging_waiting_count': imaging_waiting_count,
        'timestamp': timezone.now().strftime('%H:%M:%S'),
    })


# =============================================================================
# ADMISSION API
# =============================================================================

def _fmt_dt(dt):
    """Formatea un datetime a 'dd/mm/YYYY HH:MM' tolerando naive y aware
    (el proyecto usa USE_TZ=False, por lo que timezone.localtime falla en naive)."""
    if not dt:
        return ''
    try:
        from django.utils import timezone as _tz
        if _tz.is_aware(dt):
            dt = _tz.localtime(dt)
    except Exception:
        pass
    return dt.strftime('%d/%m/%Y %H:%M')


def notify_floor_nurses_of_admission(admission, actor=None):
    """Notifica a las enfermeras del piso/departamento cuando se hospitaliza
    a un paciente (asignacion de habitacion). Usa el sistema de notificaciones.
    Devuelve la cantidad de enfermeras notificadas."""
    try:
        from ui.models import Notification, NotificationType
        from staff.models import MedicalStaff, StaffType
        from django.urls import reverse

        department = admission.department or (admission.room.department if admission.room_id else None)
        if not department:
            return 0

        # Enfermeras (con usuario) cuyo cargo pertenece al departamento de la habitacion
        nurses = MedicalStaff.objects.filter(
            staff_type=StaffType.NURSE,
            is_active=True,
            user__isnull=False,
            user__is_active=True,
        ).filter(
            Q(job_position__department=department) |
            Q(job_position__unit__department=department)
        ).select_related('user').distinct()

        # Usuarios destino: enfermeras del piso + enfermeras asignadas al paciente
        target_user_ids = set(n.user_id for n in nurses if n.user_id)
        try:
            from patients.models import NursePatientAssignment
            assigned = NursePatientAssignment.objects.filter(
                patient=admission.patient, is_active=True
            ).values_list('nurse_id', flat=True)
            target_user_ids.update(uid for uid in assigned if uid)
        except Exception:
            pass

        if actor and getattr(actor, 'id', None) in target_user_ids:
            target_user_ids.discard(actor.id)  # no notificar a quien admite

        try:
            link = reverse('nurse-admission')
        except Exception:
            link = '/enfermera/admision/'

        room_label = admission.room.room_number if admission.room_id else '--'
        bed = getattr(admission, 'bed_number', None)
        bed_txt = f", cama {bed}" if bed else ""
        patient_name = admission.patient.full_name if admission.patient_id else 'Paciente'

        from users.models import User
        count = 0
        for user in User.objects.filter(id__in=target_user_ids, is_active=True):
            Notification.create_notification(
                user=user,
                title='Nuevo paciente hospitalizado',
                message=f'{patient_name} fue ingresado en {department.name}, habitacion {room_label}{bed_txt}.',
                notification_type=NotificationType.PATIENT,
                icon='bed',
                link=link,
            )
            count += 1
        return count
    except Exception:
        return 0


@nurse_required
def api_admissions(request):
    """List admissions or create new admission."""
    import json
    from rooms.models import Room, RoomAllotment, RoomStatus, AllotmentStatus
    from patients.models import Patient
    from staff.models import MedicalStaff
    from django.utils import timezone

    if request.method == "GET":
        filter_type = request.GET.get('filter', 'active')
        today = timezone.now().date()

        # Build query based on filter
        if filter_type == 'active':
            admissions = RoomAllotment.objects.filter(
                status=AllotmentStatus.ACTIVE
            )
        elif filter_type == 'today':
            admissions = RoomAllotment.objects.filter(
                allotment_date__date=today
            )
        elif filter_type == 'discharged':
            admissions = RoomAllotment.objects.filter(
                status=AllotmentStatus.DISCHARGED
            )
        else:
            admissions = RoomAllotment.objects.filter(
                status=AllotmentStatus.ACTIVE
            )

        admissions = admissions.select_related(
            'patient', 'room', 'attending_doctor__user', 'department'
        ).order_by('-allotment_date')[:50]

        admission_list = []
        for a in admissions:
            initials = ''
            if a.patient.first_name and a.patient.last_name:
                initials = a.patient.first_name[0] + a.patient.last_name[0]
            elif a.patient.first_name:
                initials = a.patient.first_name[:2]

            admission_list.append({
                'id': a.id,
                'patient_id': a.patient_id,
                'patient_name': a.patient.full_name,
                'patient_initials': initials.upper(),
                'patient_document': a.patient.cedula or a.patient.document_number if hasattr(a.patient, 'document_number') else a.patient.cedula,
                'room_id': a.room_id,
                'room_number': a.room.room_number,
                'room_type': a.room.get_room_type_display(),
                'department': a.department.name if a.department else None,
                'doctor_id': a.attending_doctor_id,
                'doctor_name': f"Dr. {a.attending_doctor.user.last_name}" if a.attending_doctor and a.attending_doctor.user else None,
                'admission_date': a.allotment_date.strftime('%d/%m/%Y %H:%M'),
                'expected_discharge': a.expected_discharge.strftime('%Y-%m-%d') if a.expected_discharge else None,
                'status': a.status,
                'reason': a.reason,
                'days_stayed': a.days_stayed,
            })

        return JsonResponse({'success': True, 'admissions': admission_list})

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'error': 'JSON invalido'}, status=400)

        patient_id = data.get('patient_id')
        room_id = data.get('room_id')
        doctor_id = data.get('doctor_id')
        reason = data.get('reason', '')
        expected_days = data.get('expected_days', 3)

        if not patient_id or not room_id:
            return JsonResponse({'success': False, 'error': 'Paciente y habitacion requeridos'}, status=400)

        try:
            patient = Patient.objects.get(pk=patient_id)
        except Patient.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Paciente no encontrado'}, status=404)

        try:
            room = Room.objects.get(pk=room_id)
        except Room.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Habitacion no encontrada'}, status=404)

        if not room.is_available:
            return JsonResponse({'success': False, 'error': 'Habitacion no disponible'}, status=400)

        # Check if patient already has active admission
        existing = RoomAllotment.objects.filter(
            patient=patient,
            status=AllotmentStatus.ACTIVE
        ).exists()
        if existing:
            return JsonResponse({'success': False, 'error': 'Paciente ya tiene admision activa'}, status=400)

        doctor = None
        if doctor_id:
            try:
                doctor = MedicalStaff.objects.get(pk=doctor_id)
            except MedicalStaff.DoesNotExist:
                pass

        now = timezone.now()
        expected_discharge = now + timezone.timedelta(days=expected_days)

        admission = RoomAllotment.objects.create(
            room=room,
            patient=patient,
            department=room.department,
            doctor=doctor,
            allotment_date=now,
            expected_discharge=expected_discharge,
            status=AllotmentStatus.ACTIVE,
            daily_rate=room.price_per_day,
            reason=reason,
            created_by=request.user,
        )

        # Create the single invoice for this hospital stay
        try:
            admission.ensure_stay_invoice(user=request.user)
        except Exception:
            pass

        # Notify floor nurses that a new patient has been hospitalized
        notify_floor_nurses_of_admission(admission, actor=request.user)

        # Close any open emergency visit for this patient: once hospitalized,
        # the ER episode is over, so it must leave the emergency board (triage/
        # en espera) instead of lingering there after admission/discharge.
        try:
            from emergencies.models import EmergencyVisit, EmergencyVisitStatus
            open_visits = EmergencyVisit.objects.filter(patient=patient).exclude(
                status=EmergencyVisitStatus.DISCHARGED
            )
            for v in open_visits:
                EmergencyVisit.objects.filter(pk=v.pk).update(
                    status=EmergencyVisitStatus.DISCHARGED,
                    closed_at=v.closed_at or now,
                    discharge_notes=(v.discharge_notes or '') + '\n[Paciente ingresado a hospitalizacion]',
                )
        except Exception:
            pass

        return JsonResponse({
            'success': True,
            'message': f'Paciente {patient.full_name} admitido en {room.room_number}',
            'admission': {
                'id': admission.id,
                'patient_name': patient.full_name,
                'room_number': room.room_number,
            }
        })

    return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)


@nurse_required
def api_admission_detail(request, pk):
    """Get, update, or discharge an admission."""
    import json
    from rooms.models import RoomAllotment, AllotmentStatus
    from django.utils import timezone

    try:
        admission = RoomAllotment.objects.select_related(
            'patient', 'room', 'attending_doctor__user', 'department'
        ).get(pk=pk)
    except RoomAllotment.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Admision no encontrada'}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'success': True,
            'admission': {
                'id': admission.id,
                'patient_id': admission.patient_id,
                'patient_name': admission.patient.full_name,
                'patient_cedula': admission.patient.cedula,
                'room_id': admission.room_id,
                'room_number': admission.room.room_number,
                'department': admission.department.name if admission.department else None,
                'doctor_id': admission.attending_doctor_id,
                'doctor_name': f"Dr. {admission.attending_doctor.user.first_name}" if admission.attending_doctor and admission.attending_doctor.user else None,
                'admission_date': admission.allotment_date.strftime('%Y-%m-%d %H:%M'),
                'expected_discharge': admission.expected_discharge.strftime('%Y-%m-%d') if admission.expected_discharge else None,
                'status': admission.status,
                'reason': admission.reason,
                'notes': admission.notes,
                'days_stayed': admission.days_stayed,
                'total_charge': float(admission.total_room_charge),
            }
        })

    elif request.method in ["POST", "PATCH", "PUT"]:
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            data = {}

        action = data.get('action', 'update')

        if action == 'discharge':
            # The patient cannot leave with unpaid invoices
            from billing.models import Invoice, InvoiceStatus
            pending = Invoice.objects.filter(
                patient=admission.patient,
                status__in=[InvoiceStatus.DRAFT, InvoiceStatus.ISSUED],
            )
            pending_count = pending.count()
            if pending_count > 0:
                pending_total = sum(float(inv.amount or 0) for inv in pending)
                return JsonResponse({
                    'success': False,
                    'error': (
                        f'El paciente tiene {pending_count} factura(s) pendiente(s) de pago '
                        f'por un total de ${pending_total:.2f}. Debe registrar el pago en Facturas '
                        f'antes de dar de alta.'
                    ),
                    'pending_invoices': pending_count,
                    'pending_total': pending_total,
                }, status=400)
            try:
                admission.discharge(user=request.user)
            except Exception as e:
                return JsonResponse({'success': False, 'error': f'No se pudo dar de alta: {e}'}, status=400)
            return JsonResponse({
                'success': True,
                'message': f'Paciente {admission.patient.full_name} dado de alta',
                'total_charge': float(admission.total_room_charge),
                'days_stayed': admission.days_stayed,
            })

        elif action == 'update':
            if 'notes' in data:
                admission.notes = data['notes']
            if 'expected_discharge' in data:
                from datetime import datetime
                try:
                    admission.expected_discharge = datetime.strptime(data['expected_discharge'], '%Y-%m-%d')
                except ValueError:
                    pass
            admission.save()
            return JsonResponse({'success': True, 'message': 'Admision actualizada'})

    return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)


@nurse_required
def api_available_rooms(request):
    """Get available rooms for admission."""
    from rooms.models import Room, RoomStatus

    department_id = request.GET.get('department')
    room_type = request.GET.get('type')

    rooms = Room.objects.filter(
        is_active=True,
        status=RoomStatus.AVAILABLE
    ).select_related('department')

    if department_id:
        rooms = rooms.filter(department_id=department_id)
    if room_type:
        rooms = rooms.filter(room_type=room_type)

    rooms = rooms.order_by('department__name', 'floor', 'room_number')

    room_list = []
    for r in rooms:
        room_list.append({
            'id': r.id,
            'room_number': r.room_number,
            'room_type': r.room_type,
            'room_type_display': r.get_room_type_display(),
            'floor': r.floor,
            'department': r.department.name if r.department else None,
            'department_id': r.department_id,
            'capacity': r.capacity,
            'available_beds': r.available_beds,
            'price_per_day': float(r.price_per_day),
            'facilities': r.facilities_list,
        })

    return JsonResponse({'success': True, 'rooms': room_list})


@nurse_required
def api_room_stats(request):
    """Get room occupancy statistics."""
    from rooms.models import Room, RoomStatus, RoomAllotment, AllotmentStatus
    from django.db.models import Count, Q
    from django.utils import timezone

    today = timezone.now().date()

    # Overall stats
    total_rooms = Room.objects.filter(is_active=True).count()
    available_rooms = Room.objects.filter(is_active=True, status=RoomStatus.AVAILABLE).count()
    occupied_rooms = Room.objects.filter(is_active=True, status=RoomStatus.OCCUPIED).count()

    # Stats by department
    by_department_qs = Room.objects.filter(is_active=True).values(
        'department__name'
    ).annotate(
        total=Count('id'),
        available=Count('id', filter=Q(status=RoomStatus.AVAILABLE)),
        occupied=Count('id', filter=Q(status=RoomStatus.OCCUPIED))
    ).order_by('department__name')

    # Convert to dict format
    by_department = {}
    for stat in by_department_qs:
        dept_name = stat['department__name'] or 'General'
        by_department[dept_name] = {
            'total': stat['total'],
            'available': stat['available'],
            'occupied': stat['occupied'],
        }

    # Today's admissions and discharges
    today_admissions = RoomAllotment.objects.filter(allotment_date__date=today).count()
    today_discharges = RoomAllotment.objects.filter(
        actual_discharge__date=today,
        status=AllotmentStatus.DISCHARGED
    ).count()

    # Active patients count
    active_patients = RoomAllotment.objects.filter(status=AllotmentStatus.ACTIVE).count()

    return JsonResponse({
        'success': True,
        'stats': {
            'total': total_rooms,
            'available': available_rooms,
            'occupied': occupied_rooms,
            'occupancy_rate': round((occupied_rooms / total_rooms * 100) if total_rooms > 0 else 0, 1),
            'today_admissions': today_admissions,
            'today_discharges': today_discharges,
            'active_patients': active_patients,
            'by_department': by_department,
        },
    })


# =============================================================================
# EMERGENCY VISIT TO ADMISSION API
# =============================================================================

@nurse_required
def api_emergency_close_after_admission(request, pk):
    """Close an emergency visit after patient has been admitted to a room."""
    from emergencies.models import EmergencyVisit, EmergencyVisitStatus

    if request.method != "POST":
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)

    try:
        visit = EmergencyVisit.objects.get(pk=pk)
    except EmergencyVisit.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Visita de emergencia no encontrada'}, status=404)

    # Only close if the visit is in REFERRED status (waiting for admission)
    if visit.status != EmergencyVisitStatus.REFERRED:
        return JsonResponse({
            'success': False,
            'error': f'La visita debe estar en estado REFERRED para cerrar. Estado actual: {visit.status}'
        }, status=400)

    # Update the visit to DISCHARGED (hospitalization complete)
    visit.status = EmergencyVisitStatus.DISCHARGED
    visit.discharge_notes = (visit.discharge_notes or '') + '\n[Paciente ingresado a hospitalizacion]'
    visit.save()

    return JsonResponse({
        'success': True,
        'message': 'Visita de emergencia cerrada correctamente'
    })


@login_required(login_url="/")
def api_patient_crisis(request, patient_id):
    """Dispara o detiene una crisis de paciente (avisa al movil de la enfermera)."""
    import json as _json
    from django.http import JsonResponse
    from patients.models import Patient, PatientCrisis
    try:
        patient = Patient.objects.get(id=patient_id)
    except Patient.DoesNotExist:
        return JsonResponse({'error': 'Paciente no encontrado'}, status=404)
    try:
        data = _json.loads(request.body or '{}')
    except Exception:
        data = {}
    action = data.get('action', 'start')
    if action == 'stop':
        PatientCrisis.objects.filter(patient=patient, active=True).update(active=False)
        return JsonResponse({'success': True, 'stopped': True})
    crisis = PatientCrisis.objects.create(
        patient=patient,
        message=data.get('message') or 'Paciente en crisis',
        triggered_by=request.user,
    )
    # Ubicacion (departamento, piso, habitacion, cama) para el mensaje
    try:
        from patients.mobile_nurse_api import _patient_location
        loc = _patient_location(patient)
    except Exception:
        loc = {}
    partes = []
    if loc.get('departamento'):
        partes.append(loc['departamento'])
    if loc.get('piso') is not None:
        partes.append(f"Piso {loc['piso']}")
    if loc.get('habitacion'):
        partes.append(f"Hab. {loc['habitacion']}")
    if loc.get('cama') is not None:
        partes.append(f"Cama {loc['cama']}")
    ubic = " · ".join(partes)
    nombre = f"{patient.first_name} {patient.last_name}".strip()
    msg = f"{nombre} en crisis" + (f"\n{ubic}" if ubic else "")
    # Notificacion (aparece en la app) + push a las enfermeras asignadas
    try:
        from patients.models import NursePatientAssignment
        from ui.models import Notification, NotificationType
        from patients.mobile_push import send_push_to_user
        for a in NursePatientAssignment.objects.filter(patient=patient, is_active=True).select_related('nurse'):
            try:
                Notification.create_notification(
                    a.nurse, '🚨 Paciente en crisis', msg,
                    notification_type=NotificationType.ALERT, icon='exclamation-triangle',
                    link=f'/enfermera/signos-vitales/{patient.id}/',
                )
            except Exception:
                pass
            try:
                send_push_to_user(a.nurse, '🚨 CRISIS', msg, data={'type': 'CRISIS', 'patient_id': patient.id})
            except Exception:
                pass
    except Exception:
        pass
    return JsonResponse({'success': True, 'id': crisis.id})
