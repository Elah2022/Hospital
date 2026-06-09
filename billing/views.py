from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser, JSONParser
from rest_framework.response import Response

from audit.services import log_activity
from billing.models import Invoice, InvoiceStatus, Insurer, Charge, ChargeType
from billing.serializers import InvoiceSerializer, InsurerSerializer, ChargeSerializer
from users.permissions import IsAdmin, IsAdminOrReception


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.select_related("patient", "department").all()
    serializer_class = InvoiceSerializer
    filterset_fields = ("status", "department", "patient")
    search_fields = ("invoice_number", "patient__first_name", "patient__last_name")
    ordering_fields = ("created_at", "issued_at", "amount")

    def get_permissions(self):
        if self.action in ("destroy",):
            return [IsAdmin()]
        return [IsAdminOrReception()]

    def perform_create(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="CREATE_INVOICE",
            entity_type="Invoice",
            entity_id=instance.id,
            details={"status": instance.status, "department_id": instance.department_id},
            request=self.request,
        )

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        invoice = self.get_object()
        # No se puede emitir una factura vacia (sin cobros / monto 0).
        if not invoice.charges.exists() or (invoice.amount or 0) <= 0:
            return Response(
                {"detail": "No se puede emitir una factura sin cobros. Agrega al menos un cobro."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invoice.status = InvoiceStatus.ISSUED
        invoice.issued_at = timezone.now()
        invoice.issued_by = request.user
        invoice.save(update_fields=["status", "issued_at", "issued_by", "updated_at"])
        log_activity(
            user=request.user,
            action="ISSUE_INVOICE",
            entity_type="Invoice",
            entity_id=invoice.id,
            details={"status": invoice.status},
            request=request,
        )
        return Response(self.get_serializer(invoice).data)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        invoice = self.get_object()
        payment_method = request.data.get("payment_method", "")
        invoice.status = InvoiceStatus.PAID
        invoice.paid_at = timezone.now()
        if payment_method:
            invoice.payment_method = payment_method
        invoice.save(update_fields=["status", "paid_at", "payment_method", "updated_at"])
        log_activity(
            user=request.user,
            action="PAY_INVOICE",
            entity_type="Invoice",
            entity_id=invoice.id,
            details={"status": invoice.status, "payment_method": invoice.payment_method},
            request=request,
        )
        return Response(self.get_serializer(invoice).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        invoice = self.get_object()
        invoice.status = InvoiceStatus.CANCELLED
        invoice.save(update_fields=["status", "updated_at"])
        log_activity(
            user=request.user,
            action="CANCEL_INVOICE",
            entity_type="Invoice",
            entity_id=invoice.id,
            details={"status": invoice.status},
            request=request,
        )
        return Response(self.get_serializer(invoice).data)


class InsurerViewSet(viewsets.ModelViewSet):
    """ViewSet para gestionar aseguradoras"""
    queryset = Insurer.objects.all()
    serializer_class = InsurerSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ("is_active",)
    search_fields = ("name", "code", "ruc")
    ordering_fields = ("name", "created_at")

    def get_permissions(self):
        if self.action in ("destroy",):
            return [IsAdmin()]
        return [IsAdminOrReception()]

    def perform_create(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="CREATE_INSURER",
            entity_type="Insurer",
            entity_id=instance.id,
            details={"name": instance.name, "code": instance.code},
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_INSURER",
            entity_type="Insurer",
            entity_id=instance.id,
            details={"name": instance.name},
            request=self.request,
        )

    def perform_destroy(self, instance):
        log_activity(
            user=self.request.user,
            action="DELETE_INSURER",
            entity_type="Insurer",
            entity_id=instance.id,
            details={"name": instance.name},
            request=self.request,
        )
        instance.delete()


class ChargeViewSet(viewsets.ModelViewSet):
    """ViewSet para gestionar cobros"""
    queryset = Charge.objects.select_related(
        'invoice', 'service', 'exam', 'pharmacy_product', 'patient', 'appointment', 'created_by'
    ).all()
    serializer_class = ChargeSerializer
    filterset_fields = ('invoice', 'patient', 'service', 'charge_type')
    search_fields = ('service__name', 'exam__name', 'pharmacy_product__name',
                     'patient__first_name', 'patient__last_name', 'description')
    ordering_fields = ('created_at', 'subtotal')

    def get_permissions(self):
        if self.action in ('destroy',):
            return [IsAdmin()]
        return [IsAdminOrReception()]

    def _get_charge_item_name(self, instance):
        """Get the name of the charged item"""
        if instance.charge_type == ChargeType.SERVICE and instance.service:
            return instance.service.name
        elif instance.charge_type == ChargeType.EXAM and instance.exam:
            return instance.exam.name
        elif instance.charge_type == ChargeType.PHARMACY and instance.pharmacy_product:
            return instance.pharmacy_product.name
        return instance.description or "Cargo"

    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        log_activity(
            user=self.request.user,
            action="CREATE_CHARGE",
            entity_type="Charge",
            entity_id=instance.id,
            details={
                "item": self._get_charge_item_name(instance),
                "charge_type": instance.charge_type,
                "patient_id": instance.patient_id,
                "invoice_id": instance.invoice_id,
                "subtotal": str(instance.subtotal)
            },
            request=self.request,
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        log_activity(
            user=self.request.user,
            action="UPDATE_CHARGE",
            entity_type="Charge",
            entity_id=instance.id,
            details={
                "item": self._get_charge_item_name(instance),
                "subtotal": str(instance.subtotal)
            },
            request=self.request,
        )

    def perform_destroy(self, instance):
        log_activity(
            user=self.request.user,
            action="DELETE_CHARGE",
            entity_type="Charge",
            entity_id=instance.id,
            details={
                "item": self._get_charge_item_name(instance),
                "subtotal": str(instance.subtotal)
            },
            request=self.request,
        )
        instance.delete()

    @action(detail=False, methods=['post'])
    def quick_charge(self, request):
        """Create a service charge with automatic invoice creation"""
        from patients.models import Patient
        from ui.models import ServiceCharge

        patient_id = request.data.get('patient_id')
        service_id = request.data.get('service_id')
        quantity = request.data.get('quantity', 1)
        description = request.data.get('description', '')
        notes = request.data.get('notes', '')

        if not patient_id or not service_id:
            return Response(
                {"error": "patient_id y service_id son requeridos"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            patient = Patient.objects.get(id=patient_id)
            service = ServiceCharge.objects.get(id=service_id)
        except (Patient.DoesNotExist, ServiceCharge.DoesNotExist) as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_404_NOT_FOUND
            )

        charge = Charge.create_charge(
            patient=patient,
            service=service,
            quantity=quantity,
            user=request.user,
            description=description,
            notes=notes
        )

        log_activity(
            user=request.user,
            action="QUICK_CHARGE",
            entity_type="Charge",
            entity_id=charge.id,
            details={
                "service": service.name,
                "patient_id": patient_id,
                "invoice_id": charge.invoice_id
            },
            request=request,
        )

        return Response(ChargeSerializer(charge).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'])
    def charge_exam(self, request):
        """Create an exam charge with automatic invoice creation"""
        from patients.models import Patient
        from ui.models import MedicalExam

        patient_id = request.data.get('patient_id')
        exam_id = request.data.get('exam_id')
        quantity = request.data.get('quantity', 1)
        description = request.data.get('description', '')
        notes = request.data.get('notes', '')

        if not patient_id or not exam_id:
            return Response(
                {"error": "patient_id y exam_id son requeridos"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            patient = Patient.objects.get(id=patient_id)
            exam = MedicalExam.objects.get(id=exam_id)
        except (Patient.DoesNotExist, MedicalExam.DoesNotExist) as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_404_NOT_FOUND
            )

        charge = Charge.create_exam_charge(
            patient=patient,
            exam=exam,
            quantity=quantity,
            user=request.user,
            description=description,
            notes=notes
        )

        log_activity(
            user=request.user,
            action="CHARGE_EXAM",
            entity_type="Charge",
            entity_id=charge.id,
            details={
                "exam": exam.name,
                "patient_id": patient_id,
                "invoice_id": charge.invoice_id
            },
            request=request,
        )

        return Response(ChargeSerializer(charge).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'])
    def charge_pharmacy(self, request):
        """Create a pharmacy charge with automatic invoice creation"""
        from patients.models import Patient
        from ui.models import PharmacyProduct

        patient_id = request.data.get('patient_id')
        product_id = request.data.get('product_id')
        quantity = request.data.get('quantity', 1)
        description = request.data.get('description', '')
        notes = request.data.get('notes', '')

        if not patient_id or not product_id:
            return Response(
                {"error": "patient_id y product_id son requeridos"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            patient = Patient.objects.get(id=patient_id)
            product = PharmacyProduct.objects.get(id=product_id)
        except (Patient.DoesNotExist, PharmacyProduct.DoesNotExist) as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_404_NOT_FOUND
            )

        charge = Charge.create_pharmacy_charge(
            patient=patient,
            product=product,
            quantity=quantity,
            user=request.user,
            description=description,
            notes=notes
        )

        log_activity(
            user=request.user,
            action="CHARGE_PHARMACY",
            entity_type="Charge",
            entity_id=charge.id,
            details={
                "product": product.name,
                "patient_id": patient_id,
                "invoice_id": charge.invoice_id
            },
            request=request,
        )

        return Response(ChargeSerializer(charge).data, status=status.HTTP_201_CREATED)
