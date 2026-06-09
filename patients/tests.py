from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from patients.models import Patient, PatientStatus


class PatientStatusTransitionTests(TestCase):
    def setUp(self):
        self.patient = Patient.objects.create(
            first_name="Ana",
            last_name="Lopez",
            identity_document="P-100",
            date_of_birth=date(1990, 1, 1),
            medical_status=PatientStatus.DISCHARGED,
        )

    def test_invalid_status_transition_raises_error(self):
        self.patient.medical_status = PatientStatus.ICU
        with self.assertRaises(ValidationError):
            self.patient.save()
