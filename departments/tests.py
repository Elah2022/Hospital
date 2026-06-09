from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from departments.models import Department, DepartmentCareModel, DepartmentPatientStay, DepartmentStayModel
from patients.models import Patient


class DepartmentCapacityTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(
            name="Test Emergencias",
            code="test-emergencias",
            requires_chief=False,
            care_model=DepartmentCareModel.ACUTE_CARE,
            stay_model=DepartmentStayModel.SHORT_STAY,
            max_capacity=1,
        )
        self.patient_1 = Patient.objects.create(
            first_name="Carlos",
            last_name="Mena",
            identity_document="DEP-001",
            date_of_birth=date(1995, 5, 1),
        )
        self.patient_2 = Patient.objects.create(
            first_name="Lucia",
            last_name="Lopez",
            identity_document="DEP-002",
            date_of_birth=date(1992, 7, 8),
        )

    def test_department_capacity_limit(self):
        DepartmentPatientStay.objects.create(
            patient=self.patient_1,
            department=self.department,
            reason="Observacion inicial",
            started_at=timezone.now(),
        )
        with self.assertRaises(ValidationError):
            DepartmentPatientStay.objects.create(
                patient=self.patient_2,
                department=self.department,
                reason="Sin cupo disponible",
                started_at=timezone.now(),
            )
