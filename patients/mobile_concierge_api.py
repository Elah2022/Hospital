"""
API movil del Conserje (FASE 6 del ROADMAP).

- Lista/crea tareas (limpieza, transporte, mantenimiento).
- Marcar tarea como hecha.
- Reportar incidencia (crea una tarea de mantenimiento).
- Helper para crear tarea de limpieza + avisar a los conserjes (ej. al dar de alta).
"""
import logging

from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from patients.mobile_auth import get_user_from_token

logger = logging.getLogger(__name__)


def _require_concierge(request):
    kind, obj = get_user_from_token(request)
    if kind != 'staff' or obj.role != 'CONCIERGE':
        return None, Response({'error': 'No autorizado'}, status=status.HTTP_403_FORBIDDEN)
    return obj, None


def _serialize(t):
    return {
        'id': t.id,
        'title': t.title,
        'description': t.description,
        'task_type': t.task_type,
        'task_type_label': t.get_task_type_display(),
        'status': t.status,
        'room_number': t.room_number,
        'created_at': t.created_at.isoformat(),
    }


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def concierge_tasks(request):
    """GET: tareas (pendientes primero). POST: reportar incidencia / crear tarea."""
    user, err = _require_concierge(request)
    if err:
        return err
    from patients.models import ConciergeTask

    if request.method == 'POST':
        title = (request.data.get('title') or '').strip()
        if not title:
            return Response({'error': 'El titulo es requerido'}, status=status.HTTP_400_BAD_REQUEST)
        task = ConciergeTask.objects.create(
            title=title,
            description=request.data.get('description', '') or '',
            task_type=request.data.get('task_type', 'maintenance'),
            room_number=request.data.get('room_number', '') or '',
            created_by=user,
        )
        return Response({'success': True, 'id': task.id})

    # Tareas asignadas a este conserje O sin asignar (pool comun)
    from django.db.models import Q
    tasks = ConciergeTask.objects.filter(
        Q(assigned_to=user) | Q(assigned_to__isnull=True)
    ).order_by('status', '-created_at')[:100]
    data = [_serialize(t) for t in tasks]
    return Response({'count': len(data), 'tasks': data})


@api_view(['POST'])
@permission_classes([AllowAny])
def concierge_task_done(request, task_id):
    """Marca una tarea como hecha (y se asigna a quien la completa)."""
    user, err = _require_concierge(request)
    if err:
        return err
    from patients.models import ConciergeTask
    try:
        task = ConciergeTask.objects.get(id=task_id)
    except ConciergeTask.DoesNotExist:
        return Response({'error': 'Tarea no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    task.status = 'done'
    task.completed_at = timezone.now()
    if task.assigned_to_id is None:
        task.assigned_to = user
    task.save(update_fields=['status', 'completed_at', 'assigned_to'])
    return Response({'success': True, 'status': task.status})


def notify_concierges_cleaning(room_number, patient_name=''):
    """
    Crea una tarea de limpieza para una habitacion y avisa por push a TODOS
    los conserjes. Evita duplicados si ya hay una pendiente para esa habitacion.
    """
    from patients.models import ConciergeTask
    from patients.mobile_push import send_push_to_user
    from users.models import User

    if not room_number:
        return 0

    # Evitar duplicados: si ya hay una limpieza pendiente para esa habitacion,
    # no creamos otra ni reenviamos push.
    exists = ConciergeTask.objects.filter(
        room_number=str(room_number), task_type='cleaning', status='pending'
    ).exists()
    if exists:
        return 0

    ConciergeTask.objects.create(
        title=f"Limpiar habitacion {room_number}",
        description=f"Paciente dado de alta{(': ' + patient_name) if patient_name else ''}. La habitacion requiere limpieza.",
        task_type='cleaning',
        room_number=str(room_number),
    )

    sent = 0
    for u in User.objects.filter(role='CONCIERGE', is_active=True):
        sent += send_push_to_user(
            u, "Cama por limpiar",
            f"La habitacion {room_number} necesita limpieza.",
            data={'type': 'CLEANING', 'room': str(room_number)},
        )
    return sent
