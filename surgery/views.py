from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import (
    OperatingRoom, Surgery, SurgeryTeamMember, SurgeryChecklist,
    SurgeryStatus, OperatingRoomStatus, OperatingRoomEquipment,
    OperatingRoomSurgeryType, OperatingRoomMaintenanceLog, SurgeryAuditLog
)
from patients.models import PatientLocation
from .serializers import (
    OperatingRoomSerializer, OperatingRoomCreateSerializer,
    OperatingRoomEquipmentSerializer, OperatingRoomSurgeryTypeSerializer,
    OperatingRoomMaintenanceLogSerializer,
    SurgeryListSerializer, SurgeryDetailSerializer,
    SurgeryCreateSerializer, SurgeryTeamMemberSerializer,
    SurgeryChecklistSerializer, CalendarSurgerySerializer
)


class OperatingRoomViewSet(viewsets.ModelViewSet):
    """API endpoint para quirofanos"""
    queryset = OperatingRoom.objects.select_related(
        'department', 'unit', 'coordinator', 'head_nurse'
    ).prefetch_related('equipment', 'allowed_surgery_types').filter(is_active=True)
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_fields = ['status', 'department', 'floor', 'room_type', 'allow_scheduling']
    search_fields = ['name', 'code']

    def get_serializer_class(self):
        if self.action in ['create', 'update', 'partial_update']:
            return OperatingRoomCreateSerializer
        return OperatingRoomSerializer

    @action(detail=False, methods=['get'])
    def available(self, request):
        """Get available operating rooms"""
        rooms = self.queryset.filter(status=OperatingRoomStatus.AVAILABLE, allow_scheduling=True)
        serializer = OperatingRoomSerializer(rooms, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def change_status(self, request, pk=None):
        """Change operating room status"""
        room = self.get_object()
        new_status = request.data.get('status')
        if new_status not in dict(OperatingRoomStatus.choices):
            return Response(
                {'error': 'Estado invalido'},
                status=status.HTTP_400_BAD_REQUEST
            )
        room.status = new_status
        room.save()
        return Response(OperatingRoomSerializer(room).data)

    @action(detail=True, methods=['post'])
    def add_equipment(self, request, pk=None):
        """Add equipment to operating room"""
        room = self.get_object()
        serializer = OperatingRoomEquipmentSerializer(data={
            'operating_room': room.id,
            **request.data
        })
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'])
    def add_maintenance_log(self, request, pk=None):
        """Add maintenance log entry"""
        room = self.get_object()
        data = {
            'operating_room': room.id,
            **request.data
        }
        serializer = OperatingRoomMaintenanceLogSerializer(data=data)
        if serializer.is_valid():
            serializer.save(created_by=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['get'])
    def maintenance_history(self, request, pk=None):
        """Get maintenance history for operating room"""
        room = self.get_object()
        logs = room.maintenance_logs.all()[:20]
        serializer = OperatingRoomMaintenanceLogSerializer(logs, many=True)
        return Response(serializer.data)


class SurgeryViewSet(viewsets.ModelViewSet):
    """API endpoint para cirugias"""
    queryset = Surgery.objects.select_related(
        'patient', 'surgeon', 'anesthesiologist', 'operating_room', 'created_by'
    ).prefetch_related('team_members', 'checklist_items')
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['status', 'surgery_type', 'priority', 'surgeon', 'operating_room', 'scheduled_date']
    search_fields = ['procedure_name', 'patient__first_name', 'patient__last_name']
    ordering_fields = ['scheduled_date', 'scheduled_start', 'created_at']
    ordering = ['scheduled_date', 'scheduled_start']

    def get_serializer_class(self):
        if self.action == 'list':
            return SurgeryListSerializer
        elif self.action in ['create', 'update', 'partial_update']:
            return SurgeryCreateSerializer
        elif self.action == 'calendar':
            return CalendarSurgerySerializer
        return SurgeryDetailSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user

        # Filter by date range
        date_from = self.request.query_params.get('date_from')
        date_to = self.request.query_params.get('date_to')
        if date_from:
            queryset = queryset.filter(scheduled_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(scheduled_date__lte=date_to)

        # Filter for doctors - only their surgeries (as surgeon or anesthesiologist)
        from django.db.models import Q
        if hasattr(user, 'staff_profile') and user.role == 'DOCTOR':
            staff = user.staff_profile
            queryset = queryset.filter(Q(surgeon=staff) | Q(anesthesiologist=staff))

        return queryset

    def perform_create(self, serializer):
        """Override to log surgery creation"""
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError as DRFValidationError
        try:
            instance = serializer.save(created_by=self.request.user)
        except DjangoValidationError as e:
            raise DRFValidationError(e.message_dict if hasattr(e, 'message_dict') else e.messages)
        SurgeryAuditLog.log(
            surgery=instance,
            action=SurgeryAuditLog.ActionType.CREATED,
            user=self.request.user,
            details=f'Cirugia programada: {instance.procedure_name} para {instance.patient.first_name} {instance.patient.last_name}',
            request=self.request
        )

    def perform_update(self, serializer):
        """Override to log surgery edits"""
        old_instance = self.get_object()
        # Capture old values for important fields
        old_values = {
            'scheduled_date': str(old_instance.scheduled_date),
            'scheduled_start': str(old_instance.scheduled_start),
            'operating_room': old_instance.operating_room.name if old_instance.operating_room else '',
            'surgeon': old_instance.surgeon.full_name if old_instance.surgeon else '',
        }

        instance = serializer.save()

        # Build details of what changed
        changes = []
        if str(instance.scheduled_date) != old_values['scheduled_date']:
            changes.append(f'Fecha: {old_values["scheduled_date"]} → {instance.scheduled_date}')
        if str(instance.scheduled_start) != old_values['scheduled_start']:
            changes.append(f'Hora: {old_values["scheduled_start"]} → {instance.scheduled_start}')
        if instance.operating_room and instance.operating_room.name != old_values['operating_room']:
            changes.append(f'Quirofano: {old_values["operating_room"]} → {instance.operating_room.name}')
        if instance.surgeon and instance.surgeon.full_name != old_values['surgeon']:
            changes.append(f'Cirujano: {old_values["surgeon"]} → {instance.surgeon.full_name}')

        if changes:
            SurgeryAuditLog.log(
                surgery=instance,
                action=SurgeryAuditLog.ActionType.EDITED,
                user=self.request.user,
                details='; '.join(changes),
                request=self.request
            )

    @action(detail=False, methods=['get'])
    def today(self, request):
        """Get today's surgeries"""
        from datetime import date
        today = date.today()
        surgeries = self.get_queryset().filter(scheduled_date=today)
        serializer = SurgeryListSerializer(surgeries, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def calendar(self, request):
        """Get surgeries for calendar view"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = CalendarSurgerySerializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def my_surgeries(self, request):
        """Get surgeries for current doctor (as surgeon or anesthesiologist)"""
        from django.db.models import Q
        user = request.user
        if not hasattr(user, 'staff_profile'):
            return Response([], status=200)  # Return empty list instead of error

        staff = user.staff_profile
        # Include surgeries where doctor is surgeon OR anesthesiologist
        surgeries = Surgery.objects.filter(
            Q(surgeon=staff) | Q(anesthesiologist=staff)
        ).order_by('-scheduled_date', 'scheduled_start')
        serializer = SurgeryListSerializer(surgeries, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def change_status(self, request, pk=None):
        """Change surgery status"""
        surgery = self.get_object()
        new_status = request.data.get('status')

        if new_status not in dict(SurgeryStatus.choices):
            return Response({'error': 'Estado invalido'}, status=400)

        # A patient can only be physically in ONE active surgery at a time.
        # Active = patient is in the surgical pipeline (preop -> URPA).
        ACTIVE_SURGERY_STATES = [
            SurgeryStatus.IN_PREOP, SurgeryStatus.PREOP,
            SurgeryStatus.IN_TRANSFER, SurgeryStatus.IN_OR,
            SurgeryStatus.IN_URPA, SurgeryStatus.RECOVERY,
        ]
        if new_status in ACTIVE_SURGERY_STATES:
            conflicting = Surgery.objects.filter(
                patient=surgery.patient,
                status__in=ACTIVE_SURGERY_STATES,
            ).exclude(pk=surgery.pk).first()
            if conflicting:
                return Response({
                    'error': (
                        f'El paciente ya tiene una cirugia en curso '
                        f'(CX-{conflicting.id:04d}: {conflicting.procedure_name}, '
                        f'estado: {conflicting.get_status_display()}). '
                        f'No puede iniciar otra cirugia hasta que la actual pase a '
                        f'habitacion, se complete o se cancele. Puede programarla, pero no iniciarla.'
                    )
                }, status=400)

        # Validate checklist is complete before moving to PREOP/IN_PREOP
        if new_status in [SurgeryStatus.PREOP, SurgeryStatus.IN_PREOP]:
            checklist_items = surgery.checklist_items.all()
            if checklist_items.exists():
                incomplete_count = checklist_items.filter(completed=False).count()
                if incomplete_count > 0:
                    return Response({
                        'error': f'Debe completar todos los items del checklist preoperatorio antes de iniciar la preparacion. Items pendientes: {incomplete_count}'
                    }, status=400)

            # Assign preoperatory unit and post if provided
            preop_unit_id = request.data.get('preop_unit_id')
            preop_post_id = request.data.get('preop_post_id')
            if preop_unit_id:
                from departments.models import DepartmentUnit, UnitPost
                try:
                    unit = DepartmentUnit.objects.get(pk=preop_unit_id)
                    surgery.preop_unit = unit
                    if preop_post_id:
                        try:
                            post = UnitPost.objects.get(pk=preop_post_id, unit=unit)
                            post.occupy(surgery.patient, surgery)
                        except UnitPost.DoesNotExist:
                            pass
                except DepartmentUnit.DoesNotExist:
                    pass

        old_status = surgery.status
        surgery.status = new_status

        # Update patient location based on surgery status
        patient = surgery.patient
        if new_status in [SurgeryStatus.PREOP, SurgeryStatus.IN_PREOP]:
            patient.current_location = PatientLocation.PREOP
            patient.save(update_fields=['current_location'])
        elif new_status == SurgeryStatus.IN_OR:
            patient.current_location = PatientLocation.OR
            patient.save(update_fields=['current_location'])
        elif new_status in [SurgeryStatus.RECOVERY, SurgeryStatus.IN_URPA]:
            patient.current_location = PatientLocation.URPA
            patient.save(update_fields=['current_location'])
        elif new_status in [SurgeryStatus.IN_ROOM, SurgeryStatus.COMPLETED]:
            patient.current_location = PatientLocation.ROOM
            patient.save(update_fields=['current_location'])

        # Registrar el movimiento de salida de la habitacion hacia cirugia/URPA
        # (el regreso a la habitacion se registra al crear la nueva asignacion).
        try:
            from rooms.models import (RoomAllotment, AllotmentStatus,
                                      RoomMovementType, log_room_movement)
            if new_status in (SurgeryStatus.IN_OR, SurgeryStatus.RECOVERY, SurgeryStatus.IN_URPA):
                active_allot = RoomAllotment.objects.filter(
                    patient=patient, status=AllotmentStatus.ACTIVE
                ).select_related('room').first()
                if active_allot:
                    last = active_allot.room.movements.filter(
                        patient=patient
                    ).order_by('-occurred_at').first()
                    already_out = last and last.event_type in (
                        RoomMovementType.TO_SURGERY, RoomMovementType.TO_URPA
                    )
                    if not already_out:
                        if new_status == SurgeryStatus.IN_OR:
                            ev, det = RoomMovementType.TO_SURGERY, f'Cirugia: {surgery.procedure_name}'
                        else:
                            ev, det = RoomMovementType.TO_URPA, 'Traslado a URPA / recuperacion'
                        log_room_movement(active_allot.room, patient, ev, detail=det,
                                          user=request.user, allotment=active_allot)
        except Exception:
            pass

        # Update timestamps based on status
        now = timezone.now()
        details = ''
        if new_status == SurgeryStatus.IN_OR and not surgery.actual_start:
            surgery.actual_start = now
            # Update operating room status
            surgery.operating_room.status = OperatingRoomStatus.IN_USE
            surgery.operating_room.save()
            details = f'Inicio real: {now.strftime("%d/%m/%Y %H:%M")}'
        elif new_status in [SurgeryStatus.RECOVERY, SurgeryStatus.IN_URPA]:
            # Free up operating room
            surgery.operating_room.status = OperatingRoomStatus.CLEANING
            surgery.operating_room.save()
            surgery.actual_end = now

            # Assign URPA unit if provided
            recovery_unit_id = request.data.get('recovery_unit_id')
            recovery_post_id = request.data.get('recovery_post_id')
            recovery_notes = request.data.get('recovery_notes', '')

            if recovery_unit_id:
                from departments.models import DepartmentUnit, UnitPost
                try:
                    unit = DepartmentUnit.objects.get(pk=recovery_unit_id)
                    surgery.recovery_unit = unit
                    details = f'Unidad URPA: {unit.name}'

                    # Occupy post if provided
                    if recovery_post_id:
                        try:
                            post = UnitPost.objects.get(pk=recovery_post_id, unit=unit)
                            post.occupy(surgery.patient, surgery)
                            details += f' - Puesto: {post.code}'

                            SurgeryAuditLog.log(
                                surgery=surgery,
                                action=SurgeryAuditLog.ActionType.ROOM_ASSIGNED,
                                user=request.user,
                                new_value=f'{unit.name} - {post.code}',
                                details=f'Paciente asignado a puesto {post.code} en {unit.name}' +
                                        (f' (Enfermera: {post.assigned_nurse.full_name})' if post.assigned_nurse else ''),
                                request=request
                            )
                        except UnitPost.DoesNotExist:
                            pass  # Post not found, continue without assigning
                        except ValidationError as e:
                            # Error de validación (ej: enfermera sin turno activo)
                            error_msg = e.message_dict if hasattr(e, 'message_dict') else str(e)
                            if isinstance(error_msg, dict):
                                error_msg = '; '.join([f"{k}: {v[0] if isinstance(v, list) else v}" for k, v in error_msg.items()])
                            return Response({'error': f'No se puede asignar el puesto: {error_msg}'}, status=400)
                    else:
                        # Log URPA assignment without post
                        SurgeryAuditLog.log(
                            surgery=surgery,
                            action=SurgeryAuditLog.ActionType.ROOM_ASSIGNED,
                            user=request.user,
                            new_value=unit.name,
                            details=f'Paciente trasladado a {unit.name}',
                            request=request
                        )

                    # Add postop notes
                    if recovery_notes:
                        surgery.postop_notes = (surgery.postop_notes or '') + f'\n[URPA] {recovery_notes}'

                except DepartmentUnit.DoesNotExist:
                    return Response({'error': 'Unidad URPA no encontrada'}, status=400)

        elif new_status == SurgeryStatus.IN_ROOM:
            # Patient moved from URPA to hospitalization room — free any unit post
            from departments.models import UnitPost
            UnitPost.release_patient(surgery.patient)

            recovery_room_id = request.data.get('recovery_room_id')
            recovery_notes = request.data.get('recovery_notes', '')
            if recovery_room_id:
                from rooms.models import Room, RoomAllotment, AllotmentStatus
                try:
                    room = Room.objects.get(pk=recovery_room_id)

                    # Discharge any previous active allotment for this patient so
                    # they never end up occupying two beds at once.
                    prev_active = RoomAllotment.objects.filter(
                        patient=surgery.patient, status=AllotmentStatus.ACTIVE
                    )
                    for prev in prev_active:
                        prev.discharge(user=request.user)

                    if not room.is_available:
                        return Response({'error': 'La habitacion seleccionada no esta disponible'}, status=400)

                    # Create allotment for hospitalization
                    allotment = RoomAllotment.objects.create(
                        room=room,
                        patient=surgery.patient,
                        department=room.department,
                        attending_doctor=surgery.surgeon,
                        allotment_date=now,
                        reason=f'Hospitalizacion post-cirugia: {surgery.procedure_name}',
                        notes=recovery_notes,
                        episode=surgery.episode,
                        created_by=request.user
                    )
                    surgery.room_allotment = allotment
                    # Create the single invoice for this hospital stay
                    try:
                        allotment.ensure_stay_invoice(user=request.user)
                    except Exception:
                        pass
                    details = f'Habitacion: {room.room_number}'

                    SurgeryAuditLog.log(
                        surgery=surgery,
                        action=SurgeryAuditLog.ActionType.ROOM_ASSIGNED,
                        user=request.user,
                        new_value=room.room_number,
                        details=f'Paciente trasladado a habitacion {room.room_number}',
                        request=request
                    )

                except Room.DoesNotExist:
                    return Response({'error': 'Habitacion no encontrada'}, status=400)

        elif new_status == SurgeryStatus.CANCELLED:
            if not surgery.actual_end:
                surgery.actual_end = now
            # Free any unit post occupied by this patient
            from departments.models import UnitPost
            UnitPost.release_patient(surgery.patient)
            # Free up operating room if still in use
            if surgery.operating_room.status == OperatingRoomStatus.IN_USE:
                surgery.operating_room.status = OperatingRoomStatus.CLEANING
                surgery.operating_room.save()
            cancel_reason = request.data.get('cancel_reason', '')
            cancel_notes = request.data.get('cancel_notes', '')
            details = f'Razon: {cancel_reason}' if cancel_reason else ''
            if cancel_notes:
                details += f' - {cancel_notes}'
            # Log cancellation specifically
            SurgeryAuditLog.log(
                surgery=surgery,
                action=SurgeryAuditLog.ActionType.CANCELLED,
                user=request.user,
                old_value=dict(SurgeryStatus.choices).get(old_status, old_status),
                details=details,
                request=request
            )
        elif new_status == SurgeryStatus.POSTPONED:
            details = request.data.get('postpone_reason', '')
            # Log postponement specifically
            SurgeryAuditLog.log(
                surgery=surgery,
                action=SurgeryAuditLog.ActionType.POSTPONED,
                user=request.user,
                old_value=dict(SurgeryStatus.choices).get(old_status, old_status),
                details=details,
                request=request
            )
        elif new_status == SurgeryStatus.COMPLETED:
            # Require postoperative notes/indications before discharge
            if not surgery.postop_notes or not surgery.postop_notes.strip():
                return Response({
                    'error': 'Debe registrar las indicaciones postoperatorias antes de dar de alta al paciente'
                }, status=400)

            # Free any unit post occupied by this patient
            from departments.models import UnitPost
            UnitPost.release_patient(surgery.patient)

            if not surgery.actual_end:
                surgery.actual_end = now
            # Free up operating room if still in use
            if surgery.operating_room.status == OperatingRoomStatus.IN_USE:
                surgery.operating_room.status = OperatingRoomStatus.CLEANING
                surgery.operating_room.save()
            if surgery.actual_start and surgery.actual_end:
                duration = (surgery.actual_end - surgery.actual_start).total_seconds() / 60
                details = f'Duracion real: {int(duration)} minutos'

        surgery.save(skip_validation=True)

        # Log status change (except for CANCELLED and POSTPONED which are logged above)
        if new_status not in [SurgeryStatus.CANCELLED, SurgeryStatus.POSTPONED]:
            SurgeryAuditLog.log(
                surgery=surgery,
                action=SurgeryAuditLog.ActionType.STATUS_CHANGED,
                user=request.user,
                old_value=dict(SurgeryStatus.choices).get(old_status, old_status),
                new_value=dict(SurgeryStatus.choices).get(new_status, new_status),
                details=details,
                request=request
            )

        return Response(SurgeryDetailSerializer(surgery).data)

    @action(detail=True, methods=['post'])
    def sign_consent(self, request, pk=None):
        """Mark consent as signed"""
        surgery = self.get_object()
        surgery.consent_signed = True
        surgery.consent_signed_at = timezone.now()
        surgery.save(skip_validation=True)

        # Also mark consent checklist item
        SurgeryChecklist.objects.filter(
            surgery=surgery, item='CONSENT'
        ).update(
            completed=True,
            completed_by=request.user,
            completed_at=timezone.now()
        )

        # Log consent signature
        SurgeryAuditLog.log(
            surgery=surgery,
            action=SurgeryAuditLog.ActionType.CONSENT_SIGNED,
            user=request.user,
            details='Consentimiento marcado como firmado',
            request=request
        )

        return Response({'status': 'Consentimiento firmado'})

    @action(detail=True, methods=['post'])
    def upload_consent(self, request, pk=None):
        """Upload consent file (resets signature if re-uploading)"""
        surgery = self.get_object()
        consent_file = request.FILES.get('consent_file')

        if not consent_file:
            return Response({'error': 'No se proporcionó archivo'}, status=400)

        was_reupload = bool(surgery.consent_file)

        # Delete old file if exists
        if surgery.consent_file:
            surgery.consent_file.delete(save=False)

        surgery.consent_file = consent_file
        # Reset signature when re-uploading (requires new signature)
        surgery.consent_signed = False
        surgery.consent_signed_at = None
        surgery.save(skip_validation=True)

        # Also unmark consent checklist item
        SurgeryChecklist.objects.filter(
            surgery=surgery, item='CONSENT'
        ).update(completed=False, completed_by=None, completed_at=None)

        # Log consent upload
        SurgeryAuditLog.log(
            surgery=surgery,
            action=SurgeryAuditLog.ActionType.CONSENT_UPLOADED,
            user=request.user,
            new_value=consent_file.name,
            details='Archivo re-subido (firma reseteada)' if was_reupload else 'Archivo de consentimiento subido',
            request=request
        )

        return Response({'status': 'Archivo subido correctamente', 'has_file': True})

    @action(detail=True, methods=['post'])
    def add_notes(self, request, pk=None):
        """Add notes to surgery with status-based validation"""
        surgery = self.get_object()

        # Block all edits for cancelled or completed surgeries
        if surgery.status in ['CANCELLED', 'COMPLETED']:
            return Response({'error': 'No se pueden modificar notas en cirugias canceladas o completadas'}, status=400)

        note_type_names = {
            'preop': 'Pre-operatorias',
            'intraop': 'Intra-operatorias',
            'postop': 'Post-operatorias',
            'anesthesia': 'Anestesia',
            'complications': 'Complicaciones'
        }

        # Status-based restrictions for each note type
        preop_allowed_statuses = ['SCHEDULED', 'IN_PREOP', 'PREOP', 'IN_TRANSFER']
        intraop_allowed_statuses = ['IN_OR']
        postop_allowed_statuses = ['IN_URPA', 'RECOVERY', 'IN_ROOM']
        anesthesia_allowed_statuses = ['SCHEDULED', 'IN_PREOP', 'PREOP', 'IN_TRANSFER', 'IN_OR', 'IN_URPA', 'RECOVERY', 'IN_ROOM']
        complications_allowed_statuses = ['IN_OR', 'IN_URPA', 'RECOVERY', 'IN_ROOM']

        updated_types = []

        # Handle single note type (legacy format)
        note_type = request.data.get('type')
        if note_type:
            notes = request.data.get('notes', '')
            if note_type == 'preop':
                if surgery.status not in preop_allowed_statuses:
                    return Response({'error': 'Las notas preoperatorias solo se pueden editar antes de entrar a quirofano'}, status=400)
                surgery.preop_notes = notes
                updated_types.append('preop')
            elif note_type == 'intraop':
                if surgery.status not in intraop_allowed_statuses:
                    return Response({'error': 'Las notas intraoperatorias solo se pueden editar durante la cirugia'}, status=400)
                surgery.intraop_notes = notes
                updated_types.append('intraop')
            elif note_type == 'postop':
                if surgery.status not in postop_allowed_statuses:
                    return Response({'error': 'Las notas postoperatorias solo se pueden editar despues de salir de quirofano'}, status=400)
                surgery.postop_notes = notes
                updated_types.append('postop')
            elif note_type == 'anesthesia':
                if surgery.status not in anesthesia_allowed_statuses:
                    return Response({'error': 'Las notas de anestesia no se pueden editar en este estado'}, status=400)
                surgery.anesthesia_notes = notes
                updated_types.append('anesthesia')
            elif note_type == 'complications':
                if surgery.status not in complications_allowed_statuses:
                    return Response({'error': 'Las complicaciones solo se pueden registrar durante o despues de la cirugia'}, status=400)
                surgery.complications = notes
                updated_types.append('complications')
        else:
            # Handle multiple note types (bulk format)
            if 'preop_notes' in request.data:
                if surgery.status in preop_allowed_statuses:
                    surgery.preop_notes = request.data.get('preop_notes', '')
                    updated_types.append('preop')

            if 'intraop_notes' in request.data:
                if surgery.status in intraop_allowed_statuses:
                    surgery.intraop_notes = request.data.get('intraop_notes', '')
                    updated_types.append('intraop')

            if 'postop_notes' in request.data:
                if surgery.status in postop_allowed_statuses:
                    surgery.postop_notes = request.data.get('postop_notes', '')
                    updated_types.append('postop')

            if 'anesthesia_notes' in request.data:
                if surgery.status in anesthesia_allowed_statuses:
                    surgery.anesthesia_notes = request.data.get('anesthesia_notes', '')
                    updated_types.append('anesthesia')

            if 'complications' in request.data:
                if surgery.status in complications_allowed_statuses:
                    surgery.complications = request.data.get('complications', '')
                    updated_types.append('complications')

        if not updated_types:
            return Response({'error': 'No hay notas permitidas para editar en el estado actual'}, status=400)

        surgery.save(skip_validation=True)

        # Log notes update
        updated_names = [note_type_names.get(t, t) for t in updated_types]
        SurgeryAuditLog.log(
            surgery=surgery,
            action=SurgeryAuditLog.ActionType.NOTES_UPDATED,
            user=request.user,
            new_value=', '.join(updated_names),
            details=f'Notas actualizadas: {", ".join(updated_names).lower()}',
            request=request
        )

        return Response({'status': 'Notas guardadas', 'updated': updated_types})

    @action(detail=True, methods=['post'])
    def add_checklist_item(self, request, pk=None):
        """Add a checklist item to the surgery (standard or custom)"""
        surgery = self.get_object()
        item_code = request.data.get('item')
        custom_text = request.data.get('custom_text', '').strip()

        if not item_code:
            return Response({'error': 'Debe especificar el item'}, status=400)

        from .models import PreopChecklistItem

        # Handle custom items
        if item_code == 'CUSTOM':
            if not custom_text:
                return Response({'error': 'Debe especificar el texto del item personalizado'}, status=400)
            # Check if this exact custom item already exists
            if surgery.checklist_items.filter(item='CUSTOM', custom_text=custom_text).exists():
                return Response({'error': 'Este item personalizado ya existe'}, status=400)
        else:
            # Check if standard item already exists
            if item_code not in dict(PreopChecklistItem.choices):
                return Response({'error': 'Item de checklist invalido'}, status=400)
            if surgery.checklist_items.filter(item=item_code).exists():
                return Response({'error': 'Este item ya existe en el checklist'}, status=400)

        checklist_item = SurgeryChecklist.objects.create(
            surgery=surgery,
            item=item_code,
            custom_text=custom_text if item_code == 'CUSTOM' else ''
        )

        # Log the action
        SurgeryAuditLog.log(
            surgery=surgery,
            action=SurgeryAuditLog.ActionType.CHECKLIST_COMPLETED,
            user=request.user,
            new_value=checklist_item.get_item_display(),
            details=f'Item "{checklist_item.get_item_display()}" agregado al checklist',
            request=request
        )

        return Response({
            'id': checklist_item.id,
            'item': checklist_item.item,
            'item_display': checklist_item.get_item_display(),
            'completed': checklist_item.completed
        }, status=201)

    @action(detail=True, methods=['post'])
    def add_all_checklist_items(self, request, pk=None):
        """Add all standard checklist items to the surgery"""
        surgery = self.get_object()
        from .models import PreopChecklistItem

        existing_items = set(surgery.checklist_items.values_list('item', flat=True))
        added = []

        for item_code, item_label in PreopChecklistItem.choices:
            if item_code not in existing_items:
                SurgeryChecklist.objects.create(surgery=surgery, item=item_code)
                added.append({'code': item_code, 'label': item_label})

        if added:
            SurgeryAuditLog.log(
                surgery=surgery,
                action=SurgeryAuditLog.ActionType.CHECKLIST_COMPLETED,
                user=request.user,
                new_value=f'{len(added)} items',
                details=f'Se agregaron {len(added)} items al checklist',
                request=request
            )

        return Response({
            'added_count': len(added),
            'added': added,
            'message': f'{len(added)} items agregados' if added else 'Todos los items ya estaban agregados'
        })

    @action(detail=True, methods=['post'])
    def remove_checklist_item(self, request, pk=None):
        """Remove a checklist item from the surgery"""
        surgery = self.get_object()
        item_id = request.data.get('item_id')

        if not item_id:
            return Response({'error': 'Debe especificar el item_id'}, status=400)

        try:
            checklist_item = surgery.checklist_items.get(pk=item_id)
            item_name = checklist_item.get_item_display()
            checklist_item.delete()

            SurgeryAuditLog.log(
                surgery=surgery,
                action=SurgeryAuditLog.ActionType.CHECKLIST_UNCOMPLETED,
                user=request.user,
                old_value=item_name,
                details=f'Item "{item_name}" eliminado del checklist',
                request=request
            )

            return Response({'success': True, 'message': 'Item eliminado'})
        except SurgeryChecklist.DoesNotExist:
            return Response({'error': 'Item no encontrado'}, status=404)


class SurgeryTeamMemberViewSet(viewsets.ModelViewSet):
    """API endpoint para miembros del equipo quirurgico"""
    queryset = SurgeryTeamMember.objects.select_related('staff', 'surgery')
    serializer_class = SurgeryTeamMemberSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['surgery', 'staff', 'role']

    def perform_create(self, serializer):
        """Override to log team member addition"""
        instance = serializer.save()
        SurgeryAuditLog.log(
            surgery=instance.surgery,
            action=SurgeryAuditLog.ActionType.TEAM_ADDED,
            user=self.request.user,
            new_value=f'{instance.staff.full_name} ({instance.get_role_display()})',
            details=f'Agregado al equipo como {instance.get_role_display()}',
            request=self.request
        )

    def perform_destroy(self, instance):
        """Override to log team member removal"""
        surgery = instance.surgery
        member_info = f'{instance.staff.full_name} ({instance.get_role_display()})'
        SurgeryAuditLog.log(
            surgery=surgery,
            action=SurgeryAuditLog.ActionType.TEAM_REMOVED,
            user=self.request.user,
            old_value=member_info,
            details=f'{member_info} removido del equipo',
            request=self.request
        )
        instance.delete()


class SurgeryChecklistViewSet(viewsets.ModelViewSet):
    """API endpoint para checklist de cirugia"""
    queryset = SurgeryChecklist.objects.select_related('surgery', 'completed_by')
    serializer_class = SurgeryChecklistSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['surgery', 'completed']

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        """Mark checklist item as completed"""
        item = self.get_object()
        item.mark_completed(request.user)

        # Log checklist completion
        SurgeryAuditLog.log(
            surgery=item.surgery,
            action=SurgeryAuditLog.ActionType.CHECKLIST_COMPLETED,
            user=request.user,
            new_value=item.get_item_display(),
            details=f'Item "{item.get_item_display()}" marcado como completado',
            request=request
        )

        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=['post'])
    def uncomplete(self, request, pk=None):
        """Mark checklist item as not completed"""
        item = self.get_object()
        item.completed = False
        item.completed_by = None
        item.completed_at = None
        item.save()

        # Log checklist uncomplete
        SurgeryAuditLog.log(
            surgery=item.surgery,
            action=SurgeryAuditLog.ActionType.CHECKLIST_UNCOMPLETED,
            user=request.user,
            old_value=item.get_item_display(),
            details=f'Item "{item.get_item_display()}" desmarcado',
            request=request
        )

        return Response(self.get_serializer(item).data)
