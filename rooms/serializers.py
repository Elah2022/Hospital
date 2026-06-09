from rest_framework import serializers

from rooms.models import Room, RoomAllotment, FloorShift, ShiftNurseAssignment, ShiftType


class RoomSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    room_type_display = serializers.CharField(source='get_room_type_display', read_only=True)
    facilities = serializers.SerializerMethodField()
    available_beds = serializers.IntegerField(read_only=True)
    is_available = serializers.BooleanField(read_only=True)

    class Meta:
        model = Room
        fields = [
            'id', 'room_number', 'room_type', 'room_type_display',
            'floor', 'department', 'department_name',
            'capacity', 'occupied_beds', 'available_beds', 'is_available',
            'price_per_day', 'status', 'status_display',
            'has_tv', 'has_ac', 'has_wifi', 'has_bathroom', 'has_phone', 'has_fridge',
            'facilities', 'description', 'notes', 'is_active',
            'created_at', 'updated_at'
        ]
        read_only_fields = ('occupied_beds', 'created_at', 'updated_at')

    def get_facilities(self, obj):
        return obj.facilities_list


class RoomAllotmentSerializer(serializers.ModelSerializer):
    room_number = serializers.CharField(source='room.room_number', read_only=True)
    room_type = serializers.CharField(source='room.get_room_type_display', read_only=True)
    patient_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(source='department.name', read_only=True)
    attending_doctor_name = serializers.SerializerMethodField()
    floor_doctor_name = serializers.SerializerMethodField()
    # Backwards compatibility - read-only alias
    doctor_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    days_stayed = serializers.IntegerField(read_only=True)
    total_room_charge = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = RoomAllotment
        fields = [
            'id', 'room', 'room_number', 'room_type', 'bed_number',
            'patient', 'patient_name',
            'department', 'department_name',
            'attending_doctor', 'attending_doctor_name',
            'floor_doctor', 'floor_doctor_name',
            'doctor_name',  # Backwards compatibility (read-only)
            'allotment_date', 'expected_discharge', 'actual_discharge',
            'status', 'status_display',
            'daily_rate', 'days_stayed', 'total_room_charge',
            'episode', 'invoice', 'reason', 'notes',
            'created_by', 'created_by_name',
            'created_at', 'updated_at'
        ]
        read_only_fields = ('created_at', 'updated_at', 'created_by')

    def validate(self, attrs):
        from rooms.models import RoomAllotment, AllotmentStatus
        room = attrs.get('room') or getattr(self.instance, 'room', None)
        bed_number = attrs.get('bed_number')
        if room and bed_number:
            if bed_number < 1 or bed_number > (room.capacity or 1):
                raise serializers.ValidationError({
                    "bed_number": f"La cama debe estar entre 1 y {room.capacity}."
                })
            taken = RoomAllotment.objects.filter(
                room=room, bed_number=bed_number, status=AllotmentStatus.ACTIVE
            )
            if self.instance is not None:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                raise serializers.ValidationError({
                    "bed_number": f"La cama {bed_number} ya está ocupada en esta habitación."
                })
        return attrs

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_attending_doctor_name(self, obj):
        if not obj.attending_doctor_id:
            return ""
        if obj.attending_doctor.user:
            return f"Dr. {obj.attending_doctor.user.first_name} {obj.attending_doctor.user.last_name}".strip()
        return f"Dr. {obj.attending_doctor.first_name} {obj.attending_doctor.last_name}".strip()

    def get_floor_doctor_name(self, obj):
        if not obj.floor_doctor_id:
            return ""
        if obj.floor_doctor.user:
            return f"Dr. {obj.floor_doctor.user.first_name} {obj.floor_doctor.user.last_name}".strip()
        return f"Dr. {obj.floor_doctor.first_name} {obj.floor_doctor.last_name}".strip()

    def get_doctor_name(self, obj):
        # Backwards compatibility
        return self.get_attending_doctor_name(obj)

    def get_created_by_name(self, obj):
        if not obj.created_by_id:
            return ""
        return f"{obj.created_by.first_name} {obj.created_by.last_name}".strip()


class FloorShiftSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    shift_type_display = serializers.CharField(source='get_shift_type_display', read_only=True)
    on_duty_doctor_name = serializers.SerializerMethodField()
    head_nurse_name = serializers.SerializerMethodField()
    nurses_list = serializers.SerializerMethodField()

    class Meta:
        model = FloorShift
        fields = [
            'id', 'department', 'department_name', 'floor',
            'date', 'shift_type', 'shift_type_display',
            'on_duty_doctor', 'on_duty_doctor_name',
            'head_nurse', 'head_nurse_name',
            'nurses', 'nurses_list',
            'notes', 'is_active',
            'created_by', 'created_at', 'updated_at'
        ]
        read_only_fields = ('created_at', 'updated_at', 'created_by')

    def get_on_duty_doctor_name(self, obj):
        if not obj.on_duty_doctor:
            return ""
        if obj.on_duty_doctor.user:
            return f"Dr. {obj.on_duty_doctor.user.first_name} {obj.on_duty_doctor.user.last_name}".strip()
        return f"Dr. {obj.on_duty_doctor.first_name} {obj.on_duty_doctor.last_name}".strip()

    def get_head_nurse_name(self, obj):
        if not obj.head_nurse:
            return ""
        if obj.head_nurse.user:
            return f"{obj.head_nurse.user.first_name} {obj.head_nurse.user.last_name}".strip()
        return f"{obj.head_nurse.first_name} {obj.head_nurse.last_name}".strip()

    def get_nurses_list(self, obj):
        nurses = []
        for nurse in obj.nurses.all():
            if nurse.user:
                name = f"{nurse.user.first_name} {nurse.user.last_name}".strip()
            else:
                name = f"{nurse.first_name} {nurse.last_name}".strip()
            nurses.append({'id': nurse.id, 'name': name})
        return nurses


class ShiftNurseAssignmentSerializer(serializers.ModelSerializer):
    nurse_name = serializers.SerializerMethodField()
    patient_name = serializers.SerializerMethodField()
    room_number = serializers.CharField(source='room_allotment.room.room_number', read_only=True)
    shift_info = serializers.SerializerMethodField()

    class Meta:
        model = ShiftNurseAssignment
        fields = [
            'id', 'shift', 'shift_info',
            'nurse', 'nurse_name',
            'patient', 'patient_name',
            'room_allotment', 'room_number',
            'notes', 'created_at', 'updated_at'
        ]
        read_only_fields = ('created_at', 'updated_at')

    def get_nurse_name(self, obj):
        if not obj.nurse:
            return ""
        if obj.nurse.user:
            return f"{obj.nurse.user.first_name} {obj.nurse.user.last_name}".strip()
        return f"{obj.nurse.first_name} {obj.nurse.last_name}".strip()

    def get_patient_name(self, obj):
        if not obj.patient:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_shift_info(self, obj):
        if not obj.shift:
            return None
        return {
            'date': obj.shift.date,
            'shift_type': obj.shift.shift_type,
            'floor': obj.shift.floor
        }
