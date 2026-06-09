from rest_framework import serializers
from ui.models import DoctorReview, ClinicReview


class DoctorReviewSerializer(serializers.ModelSerializer):
    doctor_name = serializers.SerializerMethodField()
    doctor_specialty = serializers.SerializerMethodField()
    department_name = serializers.SerializerMethodField()
    reviewer_name = serializers.SerializerMethodField()
    has_response = serializers.BooleanField(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = DoctorReview
        fields = [
            'id', 'doctor', 'doctor_name', 'doctor_specialty', 'department_name',
            'patient', 'reviewer_name', 'title', 'rating', 'comment',
            'status', 'status_display', 'is_verified_patient', 'helpful_count',
            'response', 'response_date', 'responded_by', 'has_response',
            'created_at', 'updated_at'
        ]
        read_only_fields = ('created_at', 'updated_at', 'response_date', 'responded_by')

    def get_doctor_name(self, obj):
        if obj.doctor and obj.doctor.user:
            return f"Dr. {obj.doctor.user.first_name} {obj.doctor.user.last_name}"
        return ""

    def get_doctor_specialty(self, obj):
        if obj.doctor and obj.doctor.specialty:
            return obj.doctor.specialty
        return ""

    def get_department_name(self, obj):
        if obj.doctor and obj.doctor.job_position and obj.doctor.job_position.department:
            return obj.doctor.job_position.department.name
        return ""

    def get_reviewer_name(self, obj):
        return obj.reviewer_display_name


class ClinicReviewSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.SerializerMethodField()
    has_response = serializers.BooleanField(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    service_type_display = serializers.CharField(source='get_service_type_display', read_only=True)

    class Meta:
        model = ClinicReview
        fields = [
            'id', 'title', 'reviewer_name', 'patient', 'rating', 'comment',
            'category', 'category_display', 'service_type', 'service_type_display',
            'status', 'status_display', 'helpful_count',
            'response', 'response_date', 'responded_by', 'has_response',
            'created_at', 'updated_at'
        ]
        read_only_fields = ('created_at', 'updated_at', 'response_date', 'responded_by')

    def get_reviewer_name(self, obj):
        return obj.reviewer_display_name
