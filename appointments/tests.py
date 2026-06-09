from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from appointments.models import Appointment, AppointmentStatus
from departments.models import Department, DepartmentCareModel, DepartmentStayModel
from patients.models import Patient
from staff.models import JobPosition, MedicalStaff, StaffType
from users.models import User, UserRole


class AppointmentValidationTests(TestCase):
    def setUp(self):
        self.doctor_user = User.objects.create_user(username="doctor1", password="strong-pass-123", role=UserRole.DOCTOR)
        self.department = Department.objects.create(
            name="Emergencias Test A",
            code="emergencias-test-a",
            requires_chief=False,
            care_model=DepartmentCareModel.ACUTE_CARE,
            stay_model=DepartmentStayModel.SHORT_STAY,
        )
        self.job_position = JobPosition.objects.create(
            department=self.department,
            title="Medico General",
            role_code=UserRole.DOCTOR,
            staff_type=StaffType.DOCTOR,
            specialty="General",
        )
        self.doctor = MedicalStaff.objects.create(
            user=self.doctor_user,
            job_position=self.job_position,
            staff_type=StaffType.DOCTOR,
            license_number="LIC-001",
            document_id="DOC-001",
        )
        self.patient = Patient.objects.create(
            first_name="Juan",
            last_name="Perez",
            identity_document="ID-001",
            date_of_birth=datetime(1990, 1, 1).date(),
        )

    def test_overlapping_appointment_raises_error(self):
        start = timezone.now() + timedelta(days=1)
        end = start + timedelta(hours=1)
        Appointment.objects.create(patient=self.patient, doctor=self.doctor, start_at=start, end_at=end)
        with self.assertRaises(ValidationError):
            Appointment.objects.create(
                patient=self.patient,
                doctor=self.doctor,
                start_at=start + timedelta(minutes=30),
                end_at=end + timedelta(minutes=30),
            )

    def test_invalid_status_transition_raises_error(self):
        start = timezone.now() + timedelta(days=2)
        end = start + timedelta(hours=1)
        appointment = Appointment.objects.create(patient=self.patient, doctor=self.doctor, start_at=start, end_at=end)
        appointment.status = AppointmentStatus.ATTENDED
        with self.assertRaises(ValidationError):
            appointment.save()
