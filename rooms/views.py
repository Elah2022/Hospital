from django.db.models import Sum, ProtectedError
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response

from audit.services import log_activity
from rooms.models import Room, RoomAllotment, RoomStatus, AllotmentStatus, FloorShift, ShiftNurseAssignment
from rooms.serializers import RoomSerializer, RoomAllotmentSerializer, FloorShiftSerializer, ShiftNurseAssignmentSerializer
from users.permissions import IsAdmin, IsAdminOrReception


class RoomViewSet(viewsets.ModelViewSet):
    """ViewSet for managing hospital rooms"""
    queryset = Room.objects.select_related('department').all()
    serializer_class = RoomSerializer
    filterset_fields = ('department', 'room_type', 'status', 'floor', 'is_active')
    search_fields = ('room_number', 'department__name', 'description')
    ordering_fields = ('room_number', 'floor', 'price_per_day', 'capacity')

    def get_permissions(self):
        if self.action in ('destroy',):
            return [IsAdmin()]
        return [IsAdminOrReception()]

    def perform_create(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="CREATE_ROOM",
            entity_type="Room",
            entity_id=instance.id,
            details={
                "room_number": instance.room_number,
                "room_type": instance.room_type,
                "department_id": instance.department_id
            },
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_ROOM",
            entity_type="Room",
            entity_id=instance.id,
            details={"room_number": instance.room_number},
            request=self.request,
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        # Check if room has active allotments
        active_allotments = instance.allotments.filter(status=AllotmentStatus.ACTIVE).count()
        if active_allotments > 0:
            return Response(
                {"detail": f"No se puede eliminar la habitación {instance.room_number} porque tiene {active_allotments} asignación(es) activa(s). Primero debe dar de alta a los pacientes."},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            log_activity(
                user=self.request.user,
                action="DELETE_ROOM",
                entity_type="Room",
                entity_id=instance.id,
                details={"room_number": instance.room_number},
                request=self.request,
            )
            instance.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        except ProtectedError:
            return Response(
                {"detail": f"No se puede eliminar la habitación {instance.room_number} porque tiene registros asociados. Primero elimine las asignaciones relacionadas."},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=False, methods=['get'])
    def stats(self, request):
        """Get room statistics"""
        total = Room.objects.filter(is_active=True).count()
        available = Room.objects.filter(
            is_active=True, status=RoomStatus.AVAILABLE
        ).count()
        occupied = Room.objects.filter(
            is_active=True, status=RoomStatus.OCCUPIED
        ).count()
        maintenance = Room.objects.filter(
            is_active=True, status=RoomStatus.MAINTENANCE
        ).count()

        # Beds stats
        beds_data = Room.objects.filter(is_active=True).aggregate(
            total_beds=Sum('capacity'),
            occupied_beds=Sum('occupied_beds')
        )
        total_beds = beds_data['total_beds'] or 0
        occupied_beds = beds_data['occupied_beds'] or 0

        return Response({
            'total_rooms': total,
            'available_rooms': available,
            'occupied_rooms': occupied,
            'maintenance_rooms': maintenance,
            'total_beds': total_beds,
            'occupied_beds': occupied_beds,
            'available_beds': total_beds - occupied_beds,
            'occupancy_rate': round((occupied_beds / total_beds * 100), 1) if total_beds > 0 else 0
        })

    @action(detail=True, methods=['get'])
    def detail_info(self, request, pk=None):
        """Get detailed room info including current occupants"""
        room = self.get_object()
        active_allotments = room.allotments.filter(
            status=AllotmentStatus.ACTIVE
        ).select_related('patient', 'attending_doctor__user')

        # Build beds info using the real bed_number stored on each allotment
        allotment_by_bed = {}
        unplaced = []
        for allotment in active_allotments:
            if allotment.bed_number and allotment.bed_number not in allotment_by_bed:
                allotment_by_bed[allotment.bed_number] = allotment
            else:
                unplaced.append(allotment)

        beds = []
        for i in range(1, room.capacity + 1):
            bed_info = {
                'bed_number': i,
                'patient_name': None,
                'patient_id': None,
                'allotment_id': None
            }
            allotment = allotment_by_bed.get(i)
            # If no allotment has this exact bed number, fall back to any unplaced one
            if allotment is None and unplaced:
                allotment = unplaced.pop(0)
            if allotment is not None:
                bed_info['patient_name'] = f"{allotment.patient.first_name} {allotment.patient.last_name}"
                bed_info['patient_id'] = allotment.patient.id
                bed_info['allotment_id'] = allotment.id
            beds.append(bed_info)

        # Get floor display
        floor_displays = {1: '1er Piso', 2: '2do Piso', 3: '3er Piso'}
        floor_display = floor_displays.get(room.floor, f'{room.floor}° Piso')

        return Response({
            'id': room.id,
            'room_number': room.room_number,
            'room_type': room.room_type,
            'room_type_display': room.get_room_type_display(),
            'floor': floor_display,
            'department_name': room.department.name if room.department else 'N/A',
            'daily_rate': str(room.price_per_day),
            'capacity': room.capacity,
            'total_beds': room.capacity,
            'occupied_beds': room.occupied_beds,
            'available_beds': room.available_beds,
            'status': room.status,
            'status_display': room.get_status_display(),
            'facilities': room.facilities_list,
            'beds': beds,
            'current_patient': beds[0]['patient_name'] if beds and beds[0]['patient_name'] else None
        })


class RoomAllotmentViewSet(viewsets.ModelViewSet):
    """ViewSet for managing room allotments"""
    queryset = RoomAllotment.objects.select_related(
        'room', 'patient', 'department', 'attending_doctor__user', 'created_by'
    ).all()
    serializer_class = RoomAllotmentSerializer
    filterset_fields = ('room', 'patient', 'department', 'status', 'attending_doctor')
    search_fields = (
        'room__room_number', 'patient__first_name', 'patient__last_name',
        'department__name', 'reason'
    )
    ordering_fields = ('allotment_date', 'expected_discharge', 'status')

    def get_permissions(self):
        # Reception can create, edit and delete allotments
        return [IsAdminOrReception()]

    def perform_create(self, serializer):
        from emergencies.models import EmergencyVisit, EmergencyVisitStatus
        from rest_framework.exceptions import ValidationError

        patient = serializer.validated_data.get('patient')

        # Check if patient already has an active room allotment
        if RoomAllotment.objects.filter(patient=patient, status=AllotmentStatus.ACTIVE).exists():
            raise ValidationError({"patient": "Este paciente ya tiene una habitación asignada."})

        # Check if patient has been referred from emergency (passed through admission)
        has_referral = EmergencyVisit.objects.filter(
            patient=patient,
            status=EmergencyVisitStatus.REFERRED,
            referral_department__isnull=False
        ).exists()

        if not has_referral:
            raise ValidationError({"patient": "Solo se puede asignar habitación a pacientes que han pasado por admisión de emergencias."})

        instance = serializer.save(created_by=self.request.user)
        # Create the single invoice for this hospital stay
        try:
            instance.ensure_stay_invoice(user=self.request.user)
        except Exception:
            pass
        # Close the patient's open emergency visit(s): once hospitalized the ER
        # episode is over, so they must leave the emergency board instead of
        # lingering in triage/en espera after admission and discharge.
        try:
            from django.utils import timezone as _tz
            open_visits = EmergencyVisit.objects.filter(patient=patient).exclude(
                status=EmergencyVisitStatus.DISCHARGED
            )
            for v in open_visits:
                EmergencyVisit.objects.filter(pk=v.pk).update(
                    status=EmergencyVisitStatus.DISCHARGED,
                    closed_at=v.closed_at or _tz.now(),
                    discharge_notes=(v.discharge_notes or '') + '\n[Paciente ingresado a hospitalizacion]',
                )
        except Exception:
            pass
        # Notify floor nurses that a new patient has been hospitalized
        try:
            from ui.views import notify_floor_nurses_of_admission
            notify_floor_nurses_of_admission(instance, actor=self.request.user)
        except Exception:
            pass
        log_activity(
            user=self.request.user,
            action="CREATE_ALLOTMENT",
            entity_type="RoomAllotment",
            entity_id=instance.id,
            details={
                "room_number": instance.room.room_number,
                "patient_id": instance.patient_id,
                "department_id": instance.department_id
            },
            request=self.request,
        )

    def perform_update(self, serializer):
        # Detect room change (transfer) to reassign the bed number
        old_room_id = serializer.instance.room_id
        new_room = serializer.validated_data.get('room')
        if new_room is not None and new_room.id != old_room_id:
            # Clear bed so save() assigns a free bed in the new room
            serializer.instance.bed_number = None
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_ALLOTMENT",
            entity_type="RoomAllotment",
            entity_id=instance.id,
            details={
                "room_number": instance.room.room_number,
                "status": instance.status
            },
            request=self.request,
        )

    def perform_destroy(self, instance):
        log_activity(
            user=self.request.user,
            action="DELETE_ALLOTMENT",
            entity_type="RoomAllotment",
            entity_id=instance.id,
            details={"room_number": instance.room.room_number},
            request=self.request,
        )
        instance.delete()

    @action(detail=True, methods=['post'])
    def discharge(self, request, pk=None):
        """Discharge patient from room"""
        allotment = self.get_object()
        # The patient cannot leave with unpaid invoices
        from billing.models import Invoice, InvoiceStatus
        pending = Invoice.objects.filter(
            patient=allotment.patient,
            status__in=[InvoiceStatus.DRAFT, InvoiceStatus.ISSUED],
        )
        pending_count = pending.count()
        if pending_count > 0:
            pending_total = sum(float(inv.amount or 0) for inv in pending)
            return Response(
                {"detail": (
                    f"El paciente tiene {pending_count} factura(s) pendiente(s) de pago "
                    f"por ${pending_total:.2f}. Debe registrar el pago antes de dar de alta."
                )},
                status=400,
            )
        allotment.discharge(user=request.user)
        log_activity(
            user=request.user,
            action="DISCHARGE_PATIENT",
            entity_type="RoomAllotment",
            entity_id=allotment.id,
            details={
                "room_number": allotment.room.room_number,
                "patient_id": allotment.patient_id
            },
            request=request,
        )
        return Response(self.get_serializer(allotment).data)

    @action(detail=False, methods=['get'])
    def active(self, request):
        """Get all active allotments"""
        queryset = self.get_queryset().filter(status=AllotmentStatus.ACTIVE)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class FloorShiftViewSet(viewsets.ModelViewSet):
    """ViewSet for managing floor shifts (turnos de guardia)"""
    queryset = FloorShift.objects.select_related(
        'department', 'on_duty_doctor__user', 'head_nurse__user', 'created_by'
    ).prefetch_related('nurses').all()
    serializer_class = FloorShiftSerializer
    filterset_fields = ('department', 'floor', 'date', 'shift_type', 'on_duty_doctor', 'is_active')
    search_fields = ('department__name', 'notes')
    ordering_fields = ('date', 'floor', 'shift_type')

    def get_permissions(self):
        return [IsAdminOrReception()]

    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_FLOOR_SHIFT",
            entity_type="FloorShift",
            entity_id=instance.id,
            details={
                "department": instance.department.name,
                "floor": instance.floor,
                "date": str(instance.date),
                "shift_type": instance.shift_type
            },
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_FLOOR_SHIFT",
            entity_type="FloorShift",
            entity_id=instance.id,
            details={
                "department": instance.department.name,
                "floor": instance.floor,
                "date": str(instance.date)
            },
            request=self.request,
        )

    @action(detail=False, methods=['get'])
    def current(self, request):
        """Get current shift based on time and optional department/floor filters"""
        from django.utils import timezone
        from rooms.models import ShiftType

        today = timezone.localtime().date()
        current_shift_type = FloorShift.get_current_shift_type()

        queryset = self.get_queryset().filter(
            date=today,
            shift_type=current_shift_type,
            is_active=True
        )

        # Optional filters
        department = request.query_params.get('department')
        floor = request.query_params.get('floor')

        if department:
            queryset = queryset.filter(department_id=department)
        if floor:
            queryset = queryset.filter(floor=floor)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def by_date(self, request):
        """Get shifts for a specific date"""
        date_str = request.query_params.get('date')
        if not date_str:
            return Response({"error": "date parameter required"}, status=status.HTTP_400_BAD_REQUEST)

        queryset = self.get_queryset().filter(date=date_str, is_active=True)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class ShiftNurseAssignmentViewSet(viewsets.ModelViewSet):
    """ViewSet for managing nurse-patient assignments within shifts"""
    queryset = ShiftNurseAssignment.objects.select_related(
        'shift__department', 'nurse__user', 'patient', 'room_allotment__room'
    ).all()
    serializer_class = ShiftNurseAssignmentSerializer
    filterset_fields = ('shift', 'nurse', 'patient')
    search_fields = ('patient__first_name', 'patient__last_name', 'notes')
    ordering_fields = ('created_at',)

    def get_permissions(self):
        from rest_framework.permissions import IsAuthenticated
        # Enfermera normal solo puede ver sus asignaciones (my_patients)
        # Recepción/admin pueden gestionar todo
        if self.action == 'my_patients':
            return [IsAuthenticated()]
        return [IsAdminOrReception()]

    def perform_create(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="ASSIGN_NURSE_TO_PATIENT",
            entity_type="ShiftNurseAssignment",
            entity_id=instance.id,
            details={
                "nurse_id": instance.nurse_id,
                "patient_id": instance.patient_id,
                "shift_id": instance.shift_id
            },
            request=self.request,
        )

    @action(detail=False, methods=['get'])
    def my_patients(self, request):
        """Get patients assigned to the current nurse for current shift"""
        from django.utils import timezone

        # Get current user's staff profile
        if not hasattr(request.user, 'staff_profile'):
            return Response({"error": "User has no staff profile"}, status=status.HTTP_400_BAD_REQUEST)

        nurse = request.user.staff_profile
        today = timezone.localtime().date()
        current_shift_type = FloorShift.get_current_shift_type()

        # Get current shift assignments for this nurse
        queryset = self.get_queryset().filter(
            nurse=nurse,
            shift__date=today,
            shift__shift_type=current_shift_type,
            shift__is_active=True
        )

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def by_shift(self, request):
        """Get all assignments for a specific shift"""
        shift_id = request.query_params.get('shift_id')
        if not shift_id:
            return Response({"error": "shift_id parameter required"}, status=status.HTTP_400_BAD_REQUEST)

        queryset = self.get_queryset().filter(shift_id=shift_id)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
