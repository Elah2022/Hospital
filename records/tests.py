from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from appointments.models import Appointment
from departments.models import Department, DepartmentCareModel, DepartmentStayModel
from patients.models import Patient
from records.models import MedicalRecord
from staff.models import JobPosition, MedicalStaff, StaffType
from users.models import User, UserRole


class MedicalRecordValidationTests(TestCase):
    def setUp(self):
        self.user_1 = User.objects.create_user(username="doctor_a", password="strong-pass-123", role=UserRole.DOCTOR)
        self.user_2 = User.objects.create_user(username="doctor_b", password="strong-pass-123", role=UserRole.DOCTOR)
        self.department = Department.objects.create(
            name="Emergencias Test B",
            code="emergencias-test-b",
            requires_chief=False,
            care_model=DepartmentCareModel.ACUTE_CARE,
            stay_model=DepartmentStayModel.SHORT_STAY,
        )
        self.job_position_1 = JobPosition.objects.create(
            department=self.department,
            title="Medico General 1",
            role_code=UserRole.DOCTOR,
            staff_type=StaffType.DOCTOR,
            specialty="General",
        )
        self.job_position_2 = JobPosition.objects.create(
            department=self.department,
            title="Medico General 2",
            role_code=UserRole.DOCTOR,
            staff_type=StaffType.DOCTOR,
            specialty="General",
        )
        self.doctor_1 = MedicalStaff.objects.create(
            user=self.user_1,
            job_position=self.job_position_1,
            staff_type=StaffType.DOCTOR,
            license_number="LIC-100",
            document_id="DOC-101",
        )
        self.doctor_2 = MedicalStaff.objects.create(
            user=self.user_2,
            job_position=self.job_position_2,
            staff_type=StaffType.DOCTOR,
            license_number="LIC-101",
            document_id="DOC-102",
        )
        self.patient = Patient.objects.create(
            first_name="Maria",
            last_name="Rojas",
            identity_document="ID-REC-1",
            date_of_birth=datetime(1988, 5, 10).date(),
        )
        start = timezone.now() + timedelta(days=1)
        end = start + timedelta(hours=1)
        self.appointment = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor_1,
            start_at=start,
            end_at=end,
        )

    def test_appointment_doctor_mismatch_raises_error(self):
        with self.assertRaises(ValidationError):
            MedicalRecord.objects.create(
                patient=self.patient,
                doctor=self.doctor_2,
                appointment=self.appointment,
                diagnosis="Diagnostico de prueba",
                treatment="Tratamiento de prueba",
            )
