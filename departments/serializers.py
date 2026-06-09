from rest_framework import serializers

from departments.models import (
    Department,
    DepartmentPatientStay,
    DepartmentRolePermission,
    DepartmentRolePolicy,
    DepartmentRoom,
    DepartmentStaffAssignment,
    DepartmentStaffShift,
    DepartmentUnit,
    DepartmentUnitRoomRequirement,
    DepartmentUnitStaffRequirement,
    UnitPost,
)


class DepartmentSerializer(serializers.ModelSerializer):
    current_occupancy = serializers.IntegerField(read_only=True)
    occupancy_percent = serializers.FloatField(read_only=True)
    is_over_capacity = serializers.BooleanField(read_only=True)

    class Meta:
        model = Department
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "current_occupancy", "occupancy_percent", "is_over_capacity")


class DepartmentRoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentRoom
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class DepartmentUnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentUnit
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class DepartmentUnitRoomRequirementSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentUnitRoomRequirement
        fields = "__all__"
        read_only_fields = ("created_at",)


class DepartmentUnitStaffRequirementSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentUnitStaffRequirement
        fields = "__all__"
        read_only_fields = ("created_at",)


class DepartmentStaffAssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentStaffAssignment
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class DepartmentPatientStaySerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentPatientStay
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "is_active")


class DepartmentRolePolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentRolePolicy
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class DepartmentRolePermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentRolePermission
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "created_by")


class DepartmentStaffShiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartmentStaffShift
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class UnitPostSerializer(serializers.ModelSerializer):
    unit_name = serializers.CharField(source='unit.name', read_only=True)
    department_name = serializers.CharField(source='unit.department.name', read_only=True)
    assigned_nurse_name = serializers.SerializerMethodField()
    current_patient_name = serializers.SerializerMethodField()
    is_available = serializers.BooleanField(read_only=True)
    nurse_on_shift = serializers.SerializerMethodField()

    class Meta:
        model = UnitPost
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")

    def get_assigned_nurse_name(self, obj):
        if obj.assigned_nurse:
            return obj.assigned_nurse.full_name
        return None

    def get_current_patient_name(self, obj):
        if obj.current_patient:
            return f"{obj.current_patient.first_name} {obj.current_patient.last_name}"
        return None

    def get_nurse_on_shift(self, obj):
        """Check if assigned nurse is currently on shift."""
        if not obj.assigned_nurse:
            return None
        from django.utils import timezone
        from .models import DepartmentStaffShift, StaffShiftStatus, OnCallAssignment
        nurse = obj.assigned_nurse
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
            department=obj.unit.department,
            starts_at__lte=now,
            ends_at__gte=now,
            status__in=[StaffShiftStatus.SCHEDULED, StaffShiftStatus.IN_PROGRESS]
        ).exists():
            return True

        # Check OnCallAssignment
        if OnCallAssignment.objects.filter(
            staff=nurse,
            on_call_room__department=obj.unit.department,
            date=now.date(),
            is_active=True
        ).exists():
            return True

        return False
