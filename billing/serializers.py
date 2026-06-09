from rest_framework import serializers

from billing.models import Invoice, Insurer, Charge, ChargeType


class InsurerSerializer(serializers.ModelSerializer):
    patient_copay = serializers.ReadOnlyField(source='patient_copay_percentage')

    class Meta:
        model = Insurer
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class InvoiceSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(source='department.name', read_only=True)
    insurer_name = serializers.CharField(source='insurer.name', read_only=True, allow_null=True)

    class Meta:
        model = Invoice
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "invoice_number", "issued_at", "patient_name", "department_name", "insurer_name")

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def validate(self, attrs):
        appointment = attrs.get("appointment", getattr(self.instance, "appointment", None))
        episode = attrs.get("episode", getattr(self.instance, "episode", None))
        patient = attrs.get("patient", getattr(self.instance, "patient", None))
        department = attrs.get("department", getattr(self.instance, "department", None))

        if appointment and episode:
            raise serializers.ValidationError("Solo puedes asociar cita o episodio, no ambos.")
        if appointment and patient and appointment.patient_id != patient.id:
            raise serializers.ValidationError({"patient": "El paciente no coincide con la cita."})
        if episode and patient and episode.patient_id != patient.id:
            raise serializers.ValidationError({"patient": "El paciente no coincide con el episodio."})
        if not department:
            if appointment and hasattr(appointment, "doctor") and getattr(appointment.doctor, "job_position_id", None):
                attrs["department"] = appointment.doctor.job_position.department
                department = attrs["department"]
            elif episode and episode.department_id:
                attrs["department"] = episode.department
                department = attrs["department"]
            else:
                raise serializers.ValidationError({"department": "Departamento obligatorio."})
        return attrs


class ChargeSerializer(serializers.ModelSerializer):
    # Item name computed from the charge type
    item_name = serializers.SerializerMethodField()
    item_code = serializers.SerializerMethodField()
    # Service fields (optional)
    service_name = serializers.CharField(source='service.name', read_only=True, allow_null=True)
    service_code = serializers.CharField(source='service.code', read_only=True, allow_null=True)
    service_category = serializers.CharField(source='service.category', read_only=True, allow_null=True)
    # Exam fields (optional)
    exam_name = serializers.CharField(source='exam.name', read_only=True, allow_null=True)
    exam_code = serializers.CharField(source='exam.code', read_only=True, allow_null=True)
    exam_category = serializers.CharField(source='exam.category', read_only=True, allow_null=True)
    # Pharmacy fields (optional)
    product_name = serializers.CharField(source='pharmacy_product.name', read_only=True, allow_null=True)
    product_code = serializers.CharField(source='pharmacy_product.code', read_only=True, allow_null=True)
    # Common fields
    patient_name = serializers.SerializerMethodField()
    invoice_number = serializers.CharField(source='invoice.invoice_number', read_only=True)
    invoice_status = serializers.CharField(source='invoice.status', read_only=True)
    created_by_name = serializers.SerializerMethodField()
    charge_type_display = serializers.CharField(source='get_charge_type_display', read_only=True)

    class Meta:
        model = Charge
        fields = [
            'id', 'invoice', 'invoice_number', 'invoice_status',
            'charge_type', 'charge_type_display', 'item_name', 'item_code',
            'service', 'service_name', 'service_code', 'service_category',
            'exam', 'exam_name', 'exam_code', 'exam_category',
            'pharmacy_product', 'product_name', 'product_code',
            'patient', 'patient_name', 'description', 'quantity',
            'unit_price', 'subtotal', 'appointment', 'episode',
            'notes', 'created_by', 'created_by_name',
            'created_at', 'updated_at'
        ]
        read_only_fields = ('subtotal', 'created_at', 'updated_at', 'created_by')

    def get_item_name(self, obj):
        """Get the name of the charged item based on type"""
        if obj.charge_type == ChargeType.SERVICE and obj.service:
            return obj.service.name
        elif obj.charge_type == ChargeType.EXAM and obj.exam:
            return obj.exam.name
        elif obj.charge_type == ChargeType.PHARMACY and obj.pharmacy_product:
            return obj.pharmacy_product.name
        return obj.description or "Cargo"

    def get_item_code(self, obj):
        """Get the code of the charged item based on type"""
        if obj.charge_type == ChargeType.SERVICE and obj.service:
            return obj.service.code
        elif obj.charge_type == ChargeType.EXAM and obj.exam:
            return obj.exam.code
        elif obj.charge_type == ChargeType.PHARMACY and obj.pharmacy_product:
            return obj.pharmacy_product.code
        return ""

    def get_patient_name(self, obj):
        if not obj.patient_id:
            return ""
        return f"{obj.patient.first_name} {obj.patient.last_name}".strip()

    def get_created_by_name(self, obj):
        if not obj.created_by_id:
            return ""
        return f"{obj.created_by.first_name} {obj.created_by.last_name}".strip()

    def validate(self, attrs):
        # If no invoice provided, we'll create one automatically
        invoice = attrs.get('invoice')
        patient = attrs.get('patient')
        charge_type = attrs.get('charge_type', ChargeType.SERVICE)
        service = attrs.get('service')
        exam = attrs.get('exam')
        pharmacy_product = attrs.get('pharmacy_product')

        if not patient:
            raise serializers.ValidationError({"patient": "El paciente es requerido."})

        # Validate based on charge type
        if charge_type == ChargeType.SERVICE:
            if not service:
                raise serializers.ValidationError({"service": "El servicio es requerido para cobros de servicio."})
            if 'unit_price' not in attrs:
                attrs['unit_price'] = service.base_amount
        elif charge_type == ChargeType.EXAM:
            if not exam:
                raise serializers.ValidationError({"exam": "El examen es requerido para cobros de examen."})
            if 'unit_price' not in attrs:
                attrs['unit_price'] = exam.price
        elif charge_type == ChargeType.PHARMACY:
            if not pharmacy_product:
                raise serializers.ValidationError({"pharmacy_product": "El medicamento es requerido para cobros de farmacia."})
            if 'unit_price' not in attrs:
                attrs['unit_price'] = pharmacy_product.price

        # If no invoice, find or create draft invoice
        if not invoice:
            from billing.models import InvoiceStatus
            draft_invoice = Invoice.objects.filter(
                patient=patient,
                status=InvoiceStatus.DRAFT
            ).first()

            if not draft_invoice:
                from departments.models import Department
                dept = Department.objects.first()
                draft_invoice = Invoice.objects.create(
                    patient=patient,
                    department=dept,
                    status=InvoiceStatus.DRAFT
                )
            attrs['invoice'] = draft_invoice

        return attrs
