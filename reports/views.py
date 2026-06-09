from django.db.models import Count
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from appointments.models import Appointment
from departments.models import Department, DepartmentPatientStay
from emergencies.models import EmergencyVisit, EmergencyVisitStatus
from patients.models import Patient
from users.permissions import IsClinicalOrAdministrative


class ReportsViewSet(viewsets.ViewSet):
    permission_classes = (IsClinicalOrAdministrative,)

    @action(detail=False, methods=["get"], url_path="appointments")
    def appointments_report(self, request):
        queryset = Appointment.objects.all()
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")
        doctor_id = request.query_params.get("doctor_id")

        if start_date:
            queryset = queryset.filter(start_at__date__gte=start_date)
        if end_date:
            queryset = queryset.filter(start_at__date__lte=end_date)
        if doctor_id:
            queryset = queryset.filter(doctor_id=doctor_id)

        grouped = queryset.values("status").annotate(total=Count("id")).order_by("status")
        return Response(
            {
                "total_appointments": queryset.count(),
                "by_status": list(grouped),
            }
        )

    @action(detail=False, methods=["get"], url_path="patients")
    def patients_report(self, request):
        queryset = Patient.objects.all()
        grouped = queryset.values("medical_status").annotate(total=Count("id")).order_by("medical_status")
        return Response(
            {
                "total_patients": queryset.count(),
                "by_medical_status": list(grouped),
            }
        )

    @action(detail=False, methods=["get"], url_path="departments/occupancy")
    def departments_occupancy(self, request):
        active_stays = (
            DepartmentPatientStay.objects.filter(is_active=True)
            .values("department__id", "department__name", "department__max_capacity")
            .annotate(current_occupancy=Count("id"))
            .order_by("department__name")
        )
        response = []
        for item in active_stays:
            max_capacity = item["department__max_capacity"] or 0
            occupancy_percent = round((item["current_occupancy"] / max_capacity) * 100, 2) if max_capacity > 0 else 0
            response.append(
                {
                    "department_id": item["department__id"],
                    "department_name": item["department__name"],
                    "max_capacity": max_capacity,
                    "current_occupancy": item["current_occupancy"],
                    "occupancy_percent": occupancy_percent,
                }
            )
        return Response(response)

    @action(detail=False, methods=["get"], url_path="departments/workload")
    def departments_workload(self, request):
        active_statuses = [
            EmergencyVisitStatus.REGISTERED,
            EmergencyVisitStatus.WAITING,
            EmergencyVisitStatus.IN_CONSULTATION,
            EmergencyVisitStatus.PENDING_PHARMACY,
        ]
        visit_workload = (
            EmergencyVisit.objects.filter(status__in=active_statuses)
            .values("department__id", "department__name")
            .annotate(active_visits=Count("id"))
            .order_by("-active_visits")
        )
        active_departments = Department.objects.filter(is_active=True).count()
        return Response({"active_departments": active_departments, "workload": list(visit_workload)})
