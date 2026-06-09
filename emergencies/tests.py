from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from departments.models import Department, DepartmentCareModel, DepartmentStayModel
from emergencies.models import EmergencyVisit, EmergencyVisitStatus, MedicalOrder, MedicalOrderStatus
from patients.models import Patient
from staff.models import JobPosition, MedicalStaff, StaffType
from users.models import User, UserRole


class EmergencyFlowTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(
            name="Emergencias Test",
            code="emergencias-test",
            requires_chief=False,
            care_model=DepartmentCareModel.ACUTE_CARE,
            stay_model=DepartmentStayModel.SHORT_STAY,
        )
        self.patient = Patient.objects.create(
            first_name="Pedro",
            last_name="Rios",
            identity_document="EMG-001",
            date_of_birth=date(1987, 4, 12),
        )
        self.doctor_user = User.objects.create_user(
            username="emergency_doc",
            password="strong-pass-123",
            role=UserRole.EMERGENCY_DOCTOR,
        )
        self.job_position = JobPosition.objects.create(
            department=self.department,
            title="Medico Emergencias",
            role_code=UserRole.EMERGENCY_DOCTOR,
            staff_type=StaffType.DOCTOR,
            specialty="Emergencias",
        )
        self.doctor = MedicalStaff.objects.create(
            user=self.doctor_user,
            job_position=self.job_position,
            staff_type=StaffType.DOCTOR,
            license_number="EM-LIC-1",
            document_id="DOC-EM-1",
        )
        self.pharmacist = User.objects.create_user(
            username="pharma_1",
            password="strong-pass-123",
            role=UserRole.PHARMACIST,
        )

    def test_invalid_emergency_status_transition(self):
        visit = EmergencyVisit.objects.create(
            patient=self.patient,
            department=self.department,
            reason_for_visit="Dolor toracico",
        )
        visit.status = EmergencyVisitStatus.DISCHARGED
        with self.assertRaises(ValidationError):
            visit.save()

    def test_delivered_order_cannot_be_reused(self):
        visit = EmergencyVisit.objects.create(
            patient=self.patient,
            department=self.department,
            reason_for_visit="Fiebre alta",
            status=EmergencyVisitStatus.IN_CONSULTATION,
            attending_doctor=self.doctor,
        )
        order = MedicalOrder.objects.create(
            visit=visit,
            patient=self.patient,
            prescribed_by=self.doctor,
        )
        order.status = MedicalOrderStatus.DELIVERED
        order.delivered_by = self.pharmacist
        order.delivered_at = timezone.now()
        order.save()

        order.status = MedicalOrderStatus.CANCELLED
        with self.assertRaises(ValidationError):
            order.save()
