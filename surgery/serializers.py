from rest_framework import serializers
from .models import (
    OperatingRoom, Surgery, SurgeryTeamMember, SurgeryChecklist,
    SurgeryStatus, SurgeryType, SurgeryPriority, PreopChecklistItem,
    OperatingRoomEquipment, OperatingRoomSurgeryType, OperatingRoomMaintenanceLog,
    OperatingRoomType, OperatingRoomStatus, SurgeryClassification, EmergencyPriority,
    OperatingRoomStaff, OperatingRoomStaffRole
)


class OperatingRoomEquipmentSerializer(serializers.ModelSerializer):
    equipment_type_display = serializers.CharField(source='get_equipment_type_display', read_only=True)

    class Meta:
        model = OperatingRoomEquipment
        fields = [
            'id', 'operating_room', 'equipment_type', 'equipment_type_display',
            'name', 'serial_number', 'is_operational',
            'last_maintenance', 'next_maintenance', 'notes',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class OperatingRoomSurgeryTypeSerializer(serializers.ModelSerializer):
    surgery_classification_display = serializers.CharField(
        source='get_surgery_classification_display', read_only=True
    )

    class Meta:
        model = OperatingRoomSurgeryType
        fields = [
            'id', 'operating_room', 'surgery_classification',
            'surgery_classification_display', 'is_allowed', 'notes', 'created_at'
        ]
        read_only_fields = ['created_at']


class OperatingRoomMaintenanceLogSerializer(serializers.ModelSerializer):
    maintenance_type_display = serializers.CharField(source='get_maintenance_type_display', read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = OperatingRoomMaintenanceLog
        fields = [
            'id', 'operating_room', 'maintenance_type', 'maintenance_type_display',
            'description', 'performed_by', 'performed_at', 'duration_minutes',
            'cost', 'next_scheduled', 'notes', 'created_by', 'created_by_name', 'created_at'
        ]
        read_only_fields = ['created_at', 'created_by']

    def get_created_by_name(self, obj):
        if obj.created_by:
            return obj.created_by.get_full_name()
        return None


class OperatingRoomStaffSerializer(serializers.ModelSerializer):
    staff_name = serializers.SerializerMethodField()
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = OperatingRoomStaff
        fields = [
            'id', 'operating_room', 'staff', 'staff_name', 'role', 'role_display',
            'is_primary', 'shift', 'notes', 'is_active', 'created_at'
        ]
        read_only_fields = ['created_at']

    def get_staff_name(self, obj):
        if obj.staff.user:
            return obj.staff.user.get_full_name()
        return f"{obj.staff.first_name} {obj.staff.last_name}"


class OperatingRoomSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    unit_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    room_type_display = serializers.CharField(source='get_room_type_display', read_only=True)
    emergency_priority_display = serializers.CharField(source='get_emergency_priority_display', read_only=True)
    coordinator_name = serializers.SerializerMethodField()
    head_nurse_name = serializers.SerializerMethodField()
    available_hours = serializers.CharField(read_only=True)
    equipment = OperatingRoomEquipmentSerializer(many=True, read_only=True)
    allowed_surgery_types = OperatingRoomSurgeryTypeSerializer(many=True, read_only=True)
    staff_team = OperatingRoomStaffSerializer(many=True, read_only=True)

    class Meta:
        model = OperatingRoom
        fields = [
            'id', 'name', 'code', 'unit', 'unit_name', 'floor', 'section',
            'room_type', 'room_type_display', 'department', 'department_name',
            'max_capacity', 'size_sqm',
            'status', 'status_display', 'allow_scheduling',
            'emergency_priority', 'emergency_priority_display',
            'schedule_start', 'schedule_end', 'is_24_hours', 'available_hours',
            'cleaning_time_minutes', 'turnover_time_minutes',
            'handles_isolation', 'requires_positive_pressure', 'allows_ambulatory',
            'coordinator', 'coordinator_name', 'head_nurse', 'head_nurse_name',
            'cost_center', 'has_iot_devices', 'has_integrated_display',
            'other_equipment', 'other_surgery_types', 'description', 'is_active',
            'equipment', 'allowed_surgery_types', 'staff_team',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at', 'code']

    def get_unit_name(self, obj):
        if obj.unit:
            return str(obj.unit)
        return None

    def get_coordinator_name(self, obj):
        if obj.coordinator:
            if obj.coordinator.user:
                return obj.coordinator.user.get_full_name()
            return f"{obj.coordinator.first_name} {obj.coordinator.last_name}"
        return None

    def get_head_nurse_name(self, obj):
        if obj.head_nurse:
            if obj.head_nurse.user:
                return obj.head_nurse.user.get_full_name()
            return f"{obj.head_nurse.first_name} {obj.head_nurse.last_name}"
        return None


class OperatingRoomCreateSerializer(serializers.ModelSerializer):
    """Serializer para crear/actualizar quirofanos con equipamiento y personal"""
    equipment_list = serializers.ListField(
        child=serializers.CharField(), write_only=True, required=False
    )
    surgery_types_allowed = serializers.ListField(
        child=serializers.CharField(), write_only=True, required=False
    )
    staff_team = serializers.ListField(
        child=serializers.DictField(), write_only=True, required=False
    )

    class Meta:
        model = OperatingRoom
        fields = [
            'name', 'unit', 'floor', 'section',
            'room_type', 'department',
            'max_capacity', 'size_sqm',
            'status', 'allow_scheduling', 'emergency_priority',
            'schedule_start', 'schedule_end', 'is_24_hours',
            'cleaning_time_minutes', 'turnover_time_minutes',
            'handles_isolation', 'requires_positive_pressure', 'allows_ambulatory',
            'cost_center',
            'has_iot_devices', 'has_integrated_display',
            'other_equipment', 'other_surgery_types', 'description', 'is_active',
            'equipment_list', 'surgery_types_allowed', 'staff_team'
        ]

    def create(self, validated_data):
        equipment_list = validated_data.pop('equipment_list', [])
        surgery_types = validated_data.pop('surgery_types_allowed', [])
        staff_team = validated_data.pop('staff_team', [])

        operating_room = super().create(validated_data)

        # Create equipment entries
        for eq_type in equipment_list:
            OperatingRoomEquipment.objects.create(
                operating_room=operating_room,
                equipment_type=eq_type,
                is_operational=True
            )

        # Create allowed surgery types
        for st_type in surgery_types:
            OperatingRoomSurgeryType.objects.create(
                operating_room=operating_room,
                surgery_classification=st_type,
                is_allowed=True
            )

        # Create staff team
        for staff_data in staff_team:
            OperatingRoomStaff.objects.create(
                operating_room=operating_room,
                staff_id=staff_data.get('staff'),
                role=staff_data.get('role', 'OTHER'),
                is_active=True
            )

        return operating_room

    def update(self, instance, validated_data):
        equipment_list = validated_data.pop('equipment_list', None)
        surgery_types = validated_data.pop('surgery_types_allowed', None)
        staff_team = validated_data.pop('staff_team', None)

        instance = super().update(instance, validated_data)

        # Update equipment if provided
        if equipment_list is not None:
            instance.equipment.all().delete()
            for eq_type in equipment_list:
                OperatingRoomEquipment.objects.create(
                    operating_room=instance,
                    equipment_type=eq_type,
                    is_operational=True
                )

        # Update surgery types if provided
        if surgery_types is not None:
            instance.allowed_surgery_types.all().delete()
            for st_type in surgery_types:
                OperatingRoomSurgeryType.objects.create(
                    operating_room=instance,
                    surgery_classification=st_type,
                    is_allowed=True
                )

        # Update staff team if provided
        if staff_team is not None:
            instance.staff_team.all().delete()
            for staff_data in staff_team:
                OperatingRoomStaff.objects.create(
                    operating_room=instance,
                    staff_id=staff_data.get('staff'),
                    role=staff_data.get('role', 'OTHER'),
                    is_active=True
                )

        return instance


class SurgeryTeamMemberSerializer(serializers.ModelSerializer):
    staff_name = serializers.SerializerMethodField()
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = SurgeryTeamMember
        fields = ['id', 'surgery', 'staff', 'staff_name', 'role', 'role_display', 'notes', 'created_at']
        read_only_fields = ['created_at']

    def get_staff_name(self, obj):
        if obj.staff.user:
            return obj.staff.user.get_full_name()
        return f"{obj.staff.first_name} {obj.staff.last_name}"


class SurgeryChecklistSerializer(serializers.ModelSerializer):
    item_display = serializers.CharField(source='get_item_display', read_only=True)
    completed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SurgeryChecklist
        fields = [
            'id', 'surgery', 'item', 'item_display', 'completed',
            'completed_by', 'completed_by_name', 'completed_at', 'notes',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at', 'completed_by', 'completed_at']

    def get_completed_by_name(self, obj):
        if obj.completed_by:
            return obj.completed_by.get_full_name()
        return None


class SurgeryListSerializer(serializers.ModelSerializer):
    """Serializer for surgery list view"""
    patient = serializers.SerializerMethodField()
    surgeon_name = serializers.SerializerMethodField()
    operating_room = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    type_display = serializers.CharField(source='get_surgery_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    scheduled_end = serializers.TimeField(read_only=True)

    class Meta:
        model = Surgery
        fields = [
            'id', 'patient', 'procedure_name',
            'surgeon', 'surgeon_name', 'operating_room',
            'scheduled_date', 'scheduled_start', 'scheduled_end', 'estimated_duration',
            'surgery_type', 'type_display', 'priority', 'priority_display',
            'status', 'status_display', 'consent_signed'
        ]

    def get_patient(self, obj):
        patient = obj.patient
        photo_url = None
        if patient.photo:
            try:
                photo_url = patient.photo.url
            except:
                pass
        return {
            'id': patient.id,
            'full_name': f"{patient.first_name} {patient.last_name}",
            'document_number': patient.medical_record_number or patient.document_number or '',
            'photo': photo_url
        }

    def get_operating_room(self, obj):
        if obj.operating_room:
            return {
                'id': obj.operating_room.id,
                'name': obj.operating_room.name,
                'code': obj.operating_room.code
            }
        return None

    def get_surgeon_name(self, obj):
        if obj.surgeon and obj.surgeon.user:
            return obj.surgeon.user.get_full_name()
        elif obj.surgeon:
            return f"{obj.surgeon.first_name} {obj.surgeon.last_name}"
        return ""


class SurgeryDetailSerializer(serializers.ModelSerializer):
    """Serializer for surgery detail view"""
    patient_name = serializers.SerializerMethodField()
    patient_age = serializers.IntegerField(source='patient.age', read_only=True)
    patient_gender = serializers.CharField(source='patient.get_gender_display', read_only=True)
    patient_allergies = serializers.CharField(source='patient.allergies', read_only=True)
    patient_blood_type = serializers.CharField(source='patient.blood_type', read_only=True)
    surgeon_name = serializers.SerializerMethodField()
    anesthesiologist_name = serializers.SerializerMethodField()
    operating_room_data = OperatingRoomSerializer(source='operating_room', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    type_display = serializers.CharField(source='get_surgery_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    scheduled_end = serializers.TimeField(read_only=True)
    actual_duration = serializers.IntegerField(read_only=True)
    team_members = SurgeryTeamMemberSerializer(many=True, read_only=True)
    checklist_items = SurgeryChecklistSerializer(many=True, read_only=True)
    checklist_progress = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Surgery
        fields = '__all__'

    def get_patient_name(self, obj):
        return f"{obj.patient.first_name} {obj.patient.last_name}"

    def get_surgeon_name(self, obj):
        if obj.surgeon.user:
            return obj.surgeon.user.get_full_name()
        return f"{obj.surgeon.first_name} {obj.surgeon.last_name}"

    def get_anesthesiologist_name(self, obj):
        if not obj.anesthesiologist:
            return None
        if obj.anesthesiologist.user:
            return obj.anesthesiologist.user.get_full_name()
        return f"{obj.anesthesiologist.first_name} {obj.anesthesiologist.last_name}"

    def get_checklist_progress(self, obj):
        total = obj.checklist_items.count()
        completed = obj.checklist_items.filter(completed=True).count()
        return {
            'total': total,
            'completed': completed,
            'percentage': int((completed / total * 100) if total > 0 else 0)
        }

    def get_created_by_name(self, obj):
        if obj.created_by:
            return obj.created_by.get_full_name()
        return None


class SurgeryCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating/updating surgeries"""
    class Meta:
        model = Surgery
        fields = [
            'id', 'patient', 'procedure_name', 'procedure_code', 'diagnosis', 'laterality',
            'surgery_type', 'priority', 'operating_room', 'scheduled_date',
            'scheduled_start', 'estimated_duration', 'surgeon', 'anesthesiologist',
            'requires_blood', 'blood_units', 'requires_icu', 'special_equipment',
            'preop_notes', 'episode', 'room_allotment'
        ]
        read_only_fields = ['id']

    def create(self, validated_data):
        # Set created_by from request user
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            validated_data['created_by'] = request.user

        surgery = super().create(validated_data)

        # Note: Checklist items are NOT created automatically
        # They should be added per surgery based on requirements
        # Use the checklist endpoint to add specific items

        return surgery


class CalendarSurgerySerializer(serializers.ModelSerializer):
    """Serializer for calendar view"""
    patient_name = serializers.SerializerMethodField()
    surgeon_name = serializers.SerializerMethodField()
    color = serializers.SerializerMethodField()

    class Meta:
        model = Surgery
        fields = [
            'id', 'patient_name', 'procedure_name', 'surgeon_name',
            'operating_room', 'scheduled_date', 'scheduled_start',
            'estimated_duration', 'surgery_type', 'priority', 'status', 'color'
        ]

    def get_patient_name(self, obj):
        return f"{obj.patient.first_name} {obj.patient.last_name}"

    def get_surgeon_name(self, obj):
        if obj.surgeon.user:
            return obj.surgeon.user.get_full_name()
        return f"{obj.surgeon.first_name} {obj.surgeon.last_name}"

    def get_color(self, obj):
        # Colors based on surgery type/priority
        if obj.priority == SurgeryPriority.CRITICAL:
            return '#ef4444'  # red
        elif obj.surgery_type == SurgeryType.EMERGENCY:
            return '#f97316'  # orange
        elif obj.surgery_type == SurgeryType.URGENT:
            return '#eab308'  # yellow
        elif obj.surgery_type == SurgeryType.AMBULATORY:
            return '#22c55e'  # green
        return '#3b82f6'  # blue (elective)
