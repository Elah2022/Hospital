from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Insurer(models.Model):
    """Modelo para aseguradoras/compañías de seguros médicos"""
    name = models.CharField(max_length=150, verbose_name="Nombre")
    code = models.CharField(max_length=20, unique=True, verbose_name="Código")
    ruc = models.CharField(max_length=20, blank=True, verbose_name="RUC/NIT")
    coverage_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, default=80.00,
        verbose_name="Porcentaje de cobertura"
    )
    payment_days = models.PositiveIntegerField(
        default=30, verbose_name="Días de pago"
    )
    contact_name = models.CharField(max_length=100, blank=True, verbose_name="Contacto")
    contact_phone = models.CharField(max_length=20, blank=True, verbose_name="Teléfono")
    contact_email = models.EmailField(blank=True, verbose_name="Email")
    address = models.TextField(blank=True, verbose_name="Dirección")
    notes = models.TextField(blank=True, verbose_name="Notas")
    logo = models.ImageField(
        upload_to="insurers/logos/", blank=True, null=True,
        verbose_name="Logo"
    )
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Aseguradora"
        verbose_name_plural = "Aseguradoras"

    def __str__(self):
        return f"{self.name} ({self.code})"

    @property
    def patient_copay_percentage(self):
        """Porcentaje que paga el paciente"""
        return 100 - float(self.coverage_percentage)


class InvoiceStatus(models.TextChoices):
    DRAFT = "DRAFT", "Borrador"
    ISSUED = "ISSUED", "Emitida"
    PAID = "PAID", "Pagada"
    CANCELLED = "CANCELLED", "Anulada"


class Invoice(models.Model):
    invoice_number = models.CharField(max_length=30, unique=True, blank=True)
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="invoices")
    department = models.ForeignKey("departments.Department", on_delete=models.PROTECT, related_name="invoices")
    appointment = models.ForeignKey(
        "appointments.Appointment", on_delete=models.SET_NULL, null=True, blank=True, related_name="invoices"
    )
    episode = models.ForeignKey(
        "episodes.CareEpisode", on_delete=models.SET_NULL, null=True, blank=True, related_name="invoices"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    copay = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    insurance_authorized = models.BooleanField(default=False)
    insurance_provider = models.CharField(max_length=120, blank=True)
    insurer = models.ForeignKey(
        "Insurer", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="invoices", verbose_name="Aseguradora"
    )
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=InvoiceStatus.choices, default=InvoiceStatus.DRAFT)
    payment_method = models.CharField(
        max_length=20, blank=True, verbose_name="Método de pago",
        choices=[('CASH', 'Efectivo'), ('CARD', 'Tarjeta'), ('TRANSFER', 'Transferencia'), ('INSURANCE', 'Seguro')],
    )
    paid_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de pago")
    issued_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_invoices",
    )
    issued_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["patient", "created_at"]),
        ]

    def clean(self):
        if not self.patient_id:
            raise ValidationError({"patient": "El paciente es obligatorio."})
        if not self.department_id:
            raise ValidationError({"department": "El departamento es obligatorio."})
        if self.appointment_id and self.episode_id:
            raise ValidationError({"appointment": "Solo puedes asociar cita o episodio, no ambos."})

    def save(self, *args, **kwargs):
        creating = self.pk is None
        self.full_clean()
        saved = super().save(*args, **kwargs)
        if creating and not self.invoice_number:
            self.invoice_number = f"FAC-{self.id:06d}"
            super().save(update_fields=["invoice_number"])
        return saved

    def mark_issued(self, user=None):
        self.status = InvoiceStatus.ISSUED
        self.issued_at = timezone.now()
        if user:
            self.issued_by = user
        self.save(update_fields=["status", "issued_at", "issued_by", "updated_at"])

    def __str__(self) -> str:
        return self.invoice_number or f"Factura #{self.pk}"

    def recalculate_total(self):
        """Recalculate invoice total from all charges"""
        from decimal import Decimal
        from django.db.models import Sum
        total = self.charges.aggregate(total=Sum('subtotal'))['total'] or Decimal('0')
        self.amount = total
        # Calculate copay if insurer is set
        if self.insurer:
            copay_pct = Decimal(str(self.insurer.patient_copay_percentage))
            self.copay = (total * copay_pct / Decimal('100')).quantize(Decimal('0.01'))
        else:
            self.copay = Decimal('0')
        self.save(update_fields=['amount', 'copay', 'updated_at'])

    @property
    def is_open(self):
        """Check if invoice is still open for adding charges"""
        return self.status == InvoiceStatus.DRAFT

    def close_invoice(self, user=None):
        """Close the invoice and mark it as issued"""
        self.recalculate_total()
        self.mark_issued(user)


class ChargeType(models.TextChoices):
    SERVICE = "SERVICE", "Servicio"
    EXAM = "EXAM", "Examen"
    PHARMACY = "PHARMACY", "Farmacia"


class Charge(models.Model):
    """Model for individual charges/items on an invoice"""
    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE,
        related_name='charges', verbose_name="Factura"
    )
    charge_type = models.CharField(
        max_length=20, choices=ChargeType.choices,
        default=ChargeType.SERVICE, verbose_name="Tipo de Cobro"
    )
    # Service reference (optional - used when charge_type is SERVICE)
    service = models.ForeignKey(
        'ui.ServiceCharge', on_delete=models.PROTECT,
        related_name='charges', verbose_name="Servicio",
        null=True, blank=True
    )
    # Exam reference (optional - used when charge_type is EXAM)
    exam = models.ForeignKey(
        'ui.MedicalExam', on_delete=models.PROTECT,
        related_name='charges', verbose_name="Examen",
        null=True, blank=True
    )
    # Pharmacy reference (optional - used when charge_type is PHARMACY)
    pharmacy_product = models.ForeignKey(
        'ui.PharmacyProduct', on_delete=models.PROTECT,
        related_name='charges', verbose_name="Medicamento",
        null=True, blank=True
    )
    patient = models.ForeignKey(
        'patients.Patient', on_delete=models.PROTECT,
        related_name='charges', verbose_name="Paciente"
    )
    description = models.CharField(
        max_length=255, blank=True,
        verbose_name="Descripción adicional"
    )
    quantity = models.DecimalField(
        max_digits=10, decimal_places=2, default=1,
        verbose_name="Cantidad"
    )
    unit_price = models.DecimalField(
        max_digits=12, decimal_places=2,
        verbose_name="Precio Unitario"
    )
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2,
        verbose_name="Subtotal"
    )
    # Reference to what generated this charge
    appointment = models.ForeignKey(
        'appointments.Appointment', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='charges',
        verbose_name="Cita relacionada"
    )
    episode = models.ForeignKey(
        'episodes.CareEpisode', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='charges',
        verbose_name="Episodio relacionado"
    )
    notes = models.TextField(blank=True, verbose_name="Notas")
    created_by = models.ForeignKey(
        'users.User', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='created_charges',
        verbose_name="Creado por"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Cobro"
        verbose_name_plural = "Cobros"

    @property
    def item_name(self):
        """Get the name of the charged item based on type"""
        if self.charge_type == ChargeType.SERVICE and self.service:
            return self.service.name
        elif self.charge_type == ChargeType.EXAM and self.exam:
            return self.exam.name
        elif self.charge_type == ChargeType.PHARMACY and self.pharmacy_product:
            return self.pharmacy_product.name
        return self.description or "Cargo"

    def __str__(self):
        return f"{self.item_name} x{self.quantity} - ${self.subtotal}"

    def save(self, *args, **kwargs):
        # Calculate subtotal
        self.subtotal = self.quantity * self.unit_price
        super().save(*args, **kwargs)
        # Update invoice total
        self.invoice.recalculate_total()

    def delete(self, *args, **kwargs):
        invoice = self.invoice
        super().delete(*args, **kwargs)
        # Recalculate invoice total after deletion
        invoice.recalculate_total()

    @classmethod
    def _get_or_create_draft_invoice(cls, patient, department=None, appointment=None, episode=None):
        """Get or create the invoice a charge should go to.

        If the patient is currently hospitalized (has an active room allotment),
        ALL charges go to the single invoice for that stay, so hospitalization,
        consultations, medication, etc. are billed together on one invoice.
        """
        # 1) Hospitalized patient -> use the single stay invoice
        try:
            from rooms.models import RoomAllotment, AllotmentStatus
            active_allotment = RoomAllotment.objects.filter(
                patient=patient, status=AllotmentStatus.ACTIVE
            ).select_related('invoice', 'department').first()
        except Exception:
            active_allotment = None

        if active_allotment:
            stay_invoice = active_allotment.invoice
            if stay_invoice and stay_invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.ISSUED):
                return stay_invoice
            # Create the stay invoice and link it to the allotment
            dept = active_allotment.department or department
            if not dept:
                from departments.models import Department
                dept = Department.objects.first()
            stay_invoice = Invoice.objects.create(
                patient=patient,
                department=dept,
                episode=active_allotment.episode,
                status=InvoiceStatus.DRAFT,
            )
            active_allotment.invoice = stay_invoice
            active_allotment.save(update_fields=['invoice', 'updated_at'])
            return stay_invoice

        # 2) Outpatient -> reuse the open draft invoice or create one
        invoice = Invoice.objects.filter(
            patient=patient,
            status=InvoiceStatus.DRAFT
        ).first()

        if not invoice:
            dept = department
            if not dept and appointment:
                dept = getattr(appointment, 'department', None)
            if not dept:
                from departments.models import Department
                dept = Department.objects.first()

            invoice = Invoice.objects.create(
                patient=patient,
                department=dept,
                appointment=appointment,
                episode=episode,
                status=InvoiceStatus.DRAFT
            )
        return invoice

    @classmethod
    def create_charge(cls, patient, service, quantity=1, user=None, department=None,
                      appointment=None, episode=None, description='', notes=''):
        """
        Create a service charge for a patient. Auto-creates or uses existing draft invoice.
        """
        invoice = cls._get_or_create_draft_invoice(patient, department, appointment, episode)

        unit_price = service.base_amount
        charge = cls.objects.create(
            invoice=invoice,
            charge_type=ChargeType.SERVICE,
            service=service,
            patient=patient,
            description=description or service.name,
            quantity=quantity,
            unit_price=unit_price,
            subtotal=unit_price * quantity,
            appointment=appointment,
            episode=episode,
            notes=notes,
            created_by=user
        )
        invoice.recalculate_total()
        return charge

    @classmethod
    def create_exam_charge(cls, patient, exam, quantity=1, user=None, department=None,
                           appointment=None, episode=None, description='', notes=''):
        """
        Create an exam charge for a patient. Auto-creates or uses existing draft invoice.
        """
        invoice = cls._get_or_create_draft_invoice(patient, department, appointment, episode)

        charge = cls.objects.create(
            invoice=invoice,
            charge_type=ChargeType.EXAM,
            exam=exam,
            patient=patient,
            description=description or f"Examen: {exam.name}",
            quantity=quantity,
            unit_price=exam.price,
            appointment=appointment,
            episode=episode,
            notes=notes,
            created_by=user
        )
        return charge

    @classmethod
    def create_pharmacy_charge(cls, patient, product, quantity=1, user=None, department=None,
                               appointment=None, episode=None, description='', notes=''):
        """
        Create a pharmacy charge for a patient. Auto-creates or uses existing draft invoice.
        """
        invoice = cls._get_or_create_draft_invoice(patient, department, appointment, episode)

        charge = cls.objects.create(
            invoice=invoice,
            charge_type=ChargeType.PHARMACY,
            pharmacy_product=product,
            patient=patient,
            description=description or f"Medicamento: {product.name}",
            quantity=quantity,
            unit_price=product.price,
            appointment=appointment,
            episode=episode,
            notes=notes,
            created_by=user
        )
        return charge
