from django.db import models
from django.conf import settings


class GeneralSettings(models.Model):
    """Singleton model for storing hospital general settings."""

    # Hospital Information
    hospital_name = models.CharField(max_length=200, default="Clinic Hospital", verbose_name="Nombre del Hospital")
    email_address = models.EmailField(blank=True, verbose_name="Correo Electrónico")
    phone_number = models.CharField(max_length=30, blank=True, verbose_name="Número de Teléfono")
    address = models.TextField(blank=True, verbose_name="Dirección")

    # Regional Settings
    TIME_ZONE_CHOICES = [
        ('America/Bogota', 'Colombia (GMT-5)'),
        ('America/New_York', 'Estados Unidos Este (GMT-5/-4)'),
        ('Europe/Madrid', 'España (GMT+1/+2)'),
    ]
    time_zone = models.CharField(max_length=50, choices=TIME_ZONE_CHOICES, default='America/Bogota', verbose_name="Zona Horaria")

    DATE_FORMAT_CHOICES = [
        ('MM/DD/YYYY', 'MM/DD/YYYY'),
        ('DD/MM/YYYY', 'DD/MM/YYYY'),
        ('YYYY-MM-DD', 'YYYY-MM-DD'),
        ('DD-MM-YYYY', 'DD-MM-YYYY'),
    ]
    date_format = models.CharField(max_length=20, choices=DATE_FORMAT_CHOICES, default='MM/DD/YYYY', verbose_name="Formato de Fecha")

    CURRENCY_CHOICES = [
        ('USD', 'Dólar ($)'),
        ('EUR', 'Euro (€)'),
        ('COP', 'Peso Colombiano (COP)'),
    ]
    currency = models.CharField(max_length=10, choices=CURRENCY_CHOICES, default='USD', verbose_name="Moneda")

    LANGUAGE_CHOICES = [
        ('en', 'English'),
        ('es', 'Español'),
    ]
    language = models.CharField(max_length=10, choices=LANGUAGE_CHOICES, default='es', verbose_name="Idioma")

    # Hospital Logo
    hospital_logo = models.ImageField(upload_to='settings/', blank=True, null=True, verbose_name="Logo del Hospital")

    # Appointment Hours
    appointments_open_hour = models.PositiveIntegerField(default=8, verbose_name="Hora de Apertura (Citas)")
    appointments_close_hour = models.PositiveIntegerField(default=18, verbose_name="Hora de Cierre (Citas)")

    # Laboratory Hours
    lab_open_hour = models.PositiveIntegerField(default=7, verbose_name="Hora de Apertura (Laboratorio)")
    lab_close_hour = models.PositiveIntegerField(default=17, verbose_name="Hora de Cierre (Laboratorio)")

    # Hospital Building
    hospital_floors = models.PositiveIntegerField(default=5, verbose_name="Numero de Pisos")

    # Timestamps
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Configuración General"
        verbose_name_plural = "Configuración General"

    def save(self, *args, **kwargs):
        # Ensure only one instance exists (singleton pattern)
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # Prevent deletion

    @classmethod
    def load(cls):
        obj, created = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Configuración General"


class BillingSettings(models.Model):
    """Singleton model for billing/invoicing settings."""

    # Invoice Settings
    invoice_prefix = models.CharField(
        max_length=10, default="FAC-",
        verbose_name="Prefijo de Factura",
        help_text="Ej: FAC-, INV-, HC-"
    )
    invoice_next_number = models.PositiveIntegerField(
        default=1,
        verbose_name="Próximo Número de Factura"
    )

    # Tax Settings
    tax_enabled = models.BooleanField(default=True, verbose_name="Aplicar Impuesto")
    tax_name = models.CharField(max_length=20, default="IVA", verbose_name="Nombre del Impuesto")
    tax_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, default=19.00,
        verbose_name="Porcentaje de Impuesto"
    )

    # Payment Terms
    payment_days = models.PositiveIntegerField(
        default=30,
        verbose_name="Días de Plazo de Pago"
    )
    late_fee_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, default=2.00,
        verbose_name="Recargo por Mora (%)"
    )

    # Payment Methods
    accept_cash = models.BooleanField(default=True, verbose_name="Aceptar Efectivo")
    accept_card = models.BooleanField(default=True, verbose_name="Aceptar Tarjeta")
    accept_transfer = models.BooleanField(default=True, verbose_name="Aceptar Transferencia")
    accept_check = models.BooleanField(default=False, verbose_name="Aceptar Cheque")

    # Service Price Levels with multipliers
    PRICE_LEVEL_CHOICES = [
        (1, 'Nivel 1 - Económico (70%)'),
        (2, 'Nivel 2 - Estándar (100%)'),
        (3, 'Nivel 3 - Premium (130%)'),
        (4, 'Nivel 4 - VIP (170%)'),
    ]
    default_price_level = models.PositiveSmallIntegerField(
        choices=PRICE_LEVEL_CHOICES, default=2,
        verbose_name="Nivel de Precios Predeterminado"
    )

    # Price level multipliers (editable)
    level_1_multiplier = models.DecimalField(
        max_digits=4, decimal_places=2, default=0.70,
        verbose_name="Multiplicador Nivel 1"
    )
    level_2_multiplier = models.DecimalField(
        max_digits=4, decimal_places=2, default=1.00,
        verbose_name="Multiplicador Nivel 2"
    )
    level_3_multiplier = models.DecimalField(
        max_digits=4, decimal_places=2, default=1.30,
        verbose_name="Multiplicador Nivel 3"
    )
    level_4_multiplier = models.DecimalField(
        max_digits=4, decimal_places=2, default=1.70,
        verbose_name="Multiplicador Nivel 4"
    )

    def get_multiplier(self, level):
        """Get the price multiplier for a given level."""
        multipliers = {
            1: self.level_1_multiplier,
            2: self.level_2_multiplier,
            3: self.level_3_multiplier,
            4: self.level_4_multiplier,
        }
        return float(multipliers.get(level, 1.0))

    # Discounts
    max_discount_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, default=15.00,
        verbose_name="Descuento Máximo Permitido (%)"
    )

    # Invoice Footer
    invoice_notes = models.TextField(
        blank=True,
        default="Gracias por confiar en nosotros.",
        verbose_name="Notas en Factura"
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Configuración de Facturación"
        verbose_name_plural = "Configuración de Facturación"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass

    @classmethod
    def load(cls):
        obj, created = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Configuración de Facturación"


class ServiceCategory(models.TextChoices):
    """Categories for hospital services."""
    CONSULTA = "CONSULTA", "Consultas"
    EMERGENCIA = "EMERGENCIA", "Emergencias"
    PROCEDIMIENTO = "PROCEDIMIENTO", "Procedimientos"
    HOSPITALIZACION = "HOSPITALIZACION", "Hospitalización"
    OTRO = "OTRO", "Otros"


class ServiceCharge(models.Model):
    """Model for hospital service charges/prices."""

    category = models.CharField(
        max_length=20,
        choices=ServiceCategory.choices,
        default=ServiceCategory.OTRO,
        verbose_name="Categoría"
    )
    code = models.CharField(
        max_length=20, blank=True,
        verbose_name="Código",
        help_text="Código interno del servicio"
    )
    name = models.CharField(max_length=100, verbose_name="Nombre del Servicio")
    description = models.TextField(blank=True, verbose_name="Descripción")
    base_amount = models.DecimalField(
        max_digits=10, decimal_places=2,
        default=0,
        verbose_name="Precio Base (Nivel 2)"
    )
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Cargo de Servicio"
        verbose_name_plural = "Cargos de Servicios"
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} - ${self.base_amount}"

    def get_price(self, level=2):
        """Calculate price for a specific level."""
        billing = BillingSettings.load()
        multiplier = billing.get_multiplier(level)
        return round(float(self.base_amount) * multiplier, 2)

    def get_all_prices(self):
        """Get prices for all levels."""
        return {
            1: self.get_price(1),
            2: self.get_price(2),
            3: self.get_price(3),
            4: self.get_price(4),
        }

    # Keep 'amount' as alias for backwards compatibility
    @property
    def amount(self):
        return self.base_amount


class MedicationCategory(models.TextChoices):
    """Categories for pharmacy medications."""
    ANALGESICO = "ANALGESICO", "Analgésicos"
    ANTIBIOTICO = "ANTIBIOTICO", "Antibióticos"
    ANTIINFLAMATORIO = "ANTIINFLAMATORIO", "Antiinflamatorios"
    SUERO = "SUERO", "Sueros/Soluciones"
    VITAMINA = "VITAMINA", "Vitaminas"
    OTRO = "OTRO", "Otros"


class PharmacyProduct(models.Model):
    """Model for pharmacy medications/products."""
    code = models.CharField(max_length=20, unique=True, verbose_name="Código")
    name = models.CharField(max_length=150, verbose_name="Nombre")
    generic_name = models.CharField(max_length=150, blank=True, verbose_name="Nombre Genérico")
    category = models.CharField(
        max_length=20,
        choices=MedicationCategory.choices,
        default=MedicationCategory.OTRO,
        verbose_name="Categoría"
    )
    description = models.TextField(blank=True, verbose_name="Descripción")
    storage_instructions = models.TextField(blank=True, verbose_name="Instrucciones de Almacenamiento")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="Precio")
    stock = models.PositiveIntegerField(default=0, verbose_name="Stock")
    min_stock = models.PositiveIntegerField(default=10, verbose_name="Stock Mínimo")
    max_stock = models.PositiveIntegerField(verbose_name="Stock Máximo")
    unit = models.CharField(max_length=30, default="unidad", verbose_name="Unidad")
    batch_number = models.CharField(max_length=50, blank=True, verbose_name="Número de Lote")
    supplier = models.CharField(max_length=150, blank=True, verbose_name="Proveedor")
    location = models.CharField(max_length=100, blank=True, verbose_name="Ubicación")
    expiry_date = models.DateField(null=True, blank=True, verbose_name="Fecha de Expiración")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    requires_prescription = models.BooleanField(default=False, verbose_name="Requiere Receta")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Medicamento"
        verbose_name_plural = "Medicamentos"
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.max_stock is None:
            raise ValidationError({"max_stock": "El stock máximo es obligatorio."})
        if self.max_stock < self.min_stock:
            raise ValidationError({"max_stock": "El stock máximo debe ser mayor o igual al stock mínimo."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def is_low_stock(self):
        return self.stock < self.min_stock

    @property
    def is_expired(self):
        """Check if product is already expired"""
        if not self.expiry_date:
            return False
        from datetime import date
        return self.expiry_date < date.today()

    @property
    def is_expiring_soon(self):
        """Check if product expires within 30 days (but not already expired)"""
        if not self.expiry_date:
            return False
        from datetime import date, timedelta
        today = date.today()
        return self.expiry_date >= today and self.expiry_date <= today + timedelta(days=30)

    @property
    def total_value(self):
        """Calculate total value: price × stock"""
        return self.price * self.stock


class InventoryItemCategory(models.Model):
    """Dynamic categories for inventory items."""
    name = models.CharField(max_length=50, unique=True, verbose_name="Nombre")
    color = models.CharField(max_length=7, default="#2563eb", verbose_name="Color")  # HEX color
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Categoría de Inventario"
        verbose_name_plural = "Categorías de Inventario"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Unit(models.Model):
    """Dynamic units for inventory and pharmacy items (ml, tabletas, caja, etc.)."""
    name = models.CharField(max_length=30, unique=True, verbose_name="Nombre")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Unidad"
        verbose_name_plural = "Unidades"
        ordering = ["name"]

    def __str__(self):
        return self.name


class InventoryItem(models.Model):
    """Model for inventory/supplies items."""
    code = models.CharField(max_length=20, unique=True, verbose_name="Código")
    name = models.CharField(max_length=150, verbose_name="Nombre")
    category = models.ForeignKey(
        InventoryItemCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="items",
        verbose_name="Categoría"
    )
    description = models.TextField(blank=True, verbose_name="Descripción")
    storage_instructions = models.TextField(blank=True, verbose_name="Instrucciones de Almacenamiento")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="Precio Unitario")
    stock = models.PositiveIntegerField(default=0, verbose_name="Stock")
    min_stock = models.PositiveIntegerField(default=10, verbose_name="Stock Mínimo")
    max_stock = models.PositiveIntegerField(default=100, verbose_name="Stock Máximo")
    unit = models.CharField(max_length=30, default="unidad", verbose_name="Unidad")
    location = models.CharField(max_length=100, blank=True, verbose_name="Ubicación")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Item de Inventario"
        verbose_name_plural = "Items de Inventario"
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    @property
    def is_low_stock(self):
        return self.stock < self.min_stock

    @property
    def total_value(self):
        return self.price * self.stock


class PharmacyTransactionType(models.TextChoices):
    """Types of pharmacy transactions."""
    RECEIVED = "RECEIVED", "Received"
    DISPENSED = "DISPENSED", "Dispensed"
    ADJUSTMENT = "ADJUSTMENT", "Stock Adjustment"
    EXPIRED = "EXPIRED", "Expired"
    RETURNED = "RETURNED", "Returned"


class PharmacyTransaction(models.Model):
    """Model for tracking pharmacy stock transactions."""
    product = models.ForeignKey(
        PharmacyProduct,
        on_delete=models.CASCADE,
        related_name="transactions",
        verbose_name="Producto"
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=PharmacyTransactionType.choices,
        verbose_name="Tipo"
    )
    quantity = models.IntegerField(verbose_name="Cantidad")  # Positive for in, negative for out
    previous_stock = models.PositiveIntegerField(verbose_name="Stock Anterior")
    new_stock = models.PositiveIntegerField(verbose_name="Stock Nuevo")
    reference = models.CharField(max_length=50, blank=True, verbose_name="Referencia")  # PO number, prescription, etc.
    patient_supplier = models.CharField(max_length=150, blank=True, verbose_name="Paciente/Proveedor")
    notes = models.TextField(blank=True, verbose_name="Notas")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pharmacy_transactions",
        verbose_name="Creado por"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Transacción de Farmacia"
        verbose_name_plural = "Transacciones de Farmacia"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.product.name} - {self.get_transaction_type_display()} ({self.quantity})"


class InventoryTransactionType(models.TextChoices):
    """Types of inventory transactions."""
    INITIAL = "INITIAL", "Initial Stock"
    RECEIVED = "RECEIVED", "Received"
    USED = "USED", "Used"
    ADJUSTMENT = "ADJUSTMENT", "Stock Adjustment"
    EXPIRED = "EXPIRED", "Expired"
    RETURNED = "RETURNED", "Returned"


class InventoryTransaction(models.Model):
    """Model for tracking inventory stock transactions."""
    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.CASCADE,
        related_name="transactions",
        verbose_name="Item"
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=InventoryTransactionType.choices,
        verbose_name="Tipo"
    )
    quantity = models.IntegerField(verbose_name="Cantidad")  # Positive for in, negative for out
    previous_stock = models.PositiveIntegerField(verbose_name="Stock Anterior")
    new_stock = models.PositiveIntegerField(verbose_name="Stock Nuevo")
    reference = models.CharField(max_length=50, blank=True, verbose_name="Referencia")
    notes = models.TextField(blank=True, verbose_name="Notas")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_transactions",
        verbose_name="Creado por"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Transacción de Inventario"
        verbose_name_plural = "Transacciones de Inventario"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.item.name} - {self.get_transaction_type_display()} ({self.quantity})"


class MedicalOptionCategory(models.TextChoices):
    """Categories for predefined medical options."""
    ALLERGY = "ALLERGY", "Alergias"
    MEDICATION = "MEDICATION", "Medicamentos"
    CONDITION = "CONDITION", "Condiciones Crónicas"
    FAMILY_HISTORY = "FAMILY_HISTORY", "Antecedentes Familiares"
    SYMPTOM = "SYMPTOM", "Síntomas"


class MedicalOption(models.Model):
    """Predefined options for allergies, medications, conditions, and family history."""
    category = models.CharField(
        max_length=20,
        choices=MedicalOptionCategory.choices,
        verbose_name="Categoría"
    )
    name = models.CharField(max_length=100, verbose_name="Nombre")
    name_en = models.CharField(max_length=100, blank=True, verbose_name="Nombre (Inglés)")
    order = models.PositiveIntegerField(default=0, verbose_name="Orden")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Opción Médica"
        verbose_name_plural = "Opciones Médicas"
        ordering = ["category", "order", "name"]
        unique_together = ["category", "name"]

    def __str__(self):
        return f"{self.get_category_display()} - {self.name}"


class ExamCategory(models.TextChoices):
    """Categories for medical exams."""
    LABORATORIO = "LABORATORIO", "Laboratorio"
    IMAGENES = "IMAGENES", "Imágenes"
    FUNCION_ORGANICA = "FUNCION_ORGANICA", "Función Orgánica"


class SampleType(models.TextChoices):
    """Types of samples for lab exams."""
    SANGRE = "SANGRE", "Sangre"
    ORINA = "ORINA", "Orina"
    HECES = "HECES", "Heces"
    SALIVA = "SALIVA", "Saliva"
    ESPUTO = "ESPUTO", "Esputo"
    LCR = "LCR", "Líquido Cefalorraquídeo"
    LIQUIDO_SINOVIAL = "LIQUIDO_SINOVIAL", "Líquido Sinovial"
    TEJIDO = "TEJIDO", "Tejido/Biopsia"
    SECRECION = "SECRECION", "Secreción"
    OTRO = "OTRO", "Otro"


class MedicalExam(models.Model):
    """Model for medical exams (lab tests and imaging)."""
    code = models.CharField(max_length=20, unique=True, verbose_name="Código")
    name = models.CharField(max_length=150, verbose_name="Nombre")
    category = models.CharField(
        max_length=20,
        choices=ExamCategory.choices,
        default=ExamCategory.LABORATORIO,
        verbose_name="Categoría"
    )
    sample_type = models.CharField(
        max_length=20,
        choices=SampleType.choices,
        blank=True,
        verbose_name="Tipo de Muestra"
    )
    description = models.TextField(blank=True, verbose_name="Descripción")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="Precio")
    preparation = models.TextField(blank=True, verbose_name="Preparación del Paciente")
    delivery_time = models.CharField(max_length=50, blank=True, verbose_name="Tiempo de Entrega")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Examen Médico"
        verbose_name_plural = "Exámenes Médicos"
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class LabOrderStatus(models.TextChoices):
    """Status choices for lab orders."""
    PENDING = "PENDING", "Pendiente"
    IN_PROGRESS = "IN_PROGRESS", "En Proceso"
    COMPLETED = "COMPLETED", "Completado"
    REPORTED = "REPORTED", "Reportado"
    CANCELLED = "CANCELLED", "Cancelado"


class ResultFlag(models.TextChoices):
    """Result interpretation flags."""
    NORMAL = "NORMAL", "Normal"
    ABNORMAL = "ABNORMAL", "Anormal"
    CRITICAL = "CRITICAL", "Crítico"


class LabOrder(models.Model):
    """Lab order for a patient - links patient to exam request."""
    order_number = models.CharField(max_length=20, unique=True, verbose_name="Número de Orden")
    patient = models.ForeignKey(
        'patients.Patient', on_delete=models.PROTECT, null=True, blank=True,
        related_name='lab_orders', verbose_name="Paciente"
    )
    medical_record = models.ForeignKey(
        "records.MedicalRecord",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lab_orders",
        verbose_name="Historia Clinica"
    )
    appointment = models.ForeignKey(
        "appointments.Appointment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lab_orders",
        verbose_name="Cita"
    )
    patient_name = models.CharField(max_length=200, blank=True, verbose_name="Nombre del Paciente")
    # Category determines if this is a Lab or Imaging order (can't mix)
    category = models.CharField(
        max_length=20,
        choices=ExamCategory.choices,
        default=ExamCategory.LABORATORIO,
        verbose_name="Categoría"
    )
    # Single exam field for backward compatibility (can be null if using items)
    exam = models.ForeignKey(
        MedicalExam, on_delete=models.PROTECT, null=True, blank=True,
        related_name='orders', verbose_name="Examen"
    )
    referring_doctor = models.CharField(max_length=150, blank=True, verbose_name="Doctor Referente")
    status = models.CharField(
        max_length=20,
        choices=LabOrderStatus.choices,
        default=LabOrderStatus.PENDING,
        verbose_name="Estado"
    )
    priority = models.CharField(
        max_length=20,
        choices=[("NORMAL", "Normal"), ("URGENT", "Urgente"), ("STAT", "STAT")],
        default="NORMAL",
        verbose_name="Prioridad"
    )
    notes = models.TextField(blank=True, verbose_name="Notas")
    diagnosis = models.TextField(blank=True, verbose_name="Diagnóstico", help_text="Diagnóstico o indicación clínica")

    # Imaging specific fields
    diagnostic_interpretation = models.TextField(
        blank=True,
        verbose_name="Interpretación Diagnóstica",
        help_text="Informe del radiólogo con hallazgos e interpretación"
    )
    technique = models.CharField(
        max_length=200, blank=True,
        verbose_name="Técnica Utilizada",
        help_text="Técnica radiológica empleada"
    )
    findings = models.TextField(
        blank=True,
        verbose_name="Hallazgos",
        help_text="Descripción de hallazgos radiológicos"
    )
    conclusion = models.TextField(
        blank=True,
        verbose_name="Conclusión",
        help_text="Diagnóstico radiológico"
    )

    # Dates
    ordered_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Orden")
    expires_at = models.DateField(null=True, blank=True, verbose_name="Fecha de Vencimiento")
    scheduled_at = models.DateTimeField(null=True, blank=True, verbose_name="Cita Programada")
    collected_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Recolección")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Completado")
    reported_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Reporte")

    # Staff
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='collected_lab_orders', verbose_name="Recolectado por"
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reported_lab_orders', verbose_name="Reportado por"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='created_lab_orders', verbose_name="Creado por"
    )
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='completed_lab_orders', verbose_name="Completado por"
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Orden de Laboratorio"
        verbose_name_plural = "Órdenes de Laboratorio"
        ordering = ["-ordered_at"]

    def __str__(self):
        return f"{self.order_number} - {self.patient}"

    @property
    def turnaround_time(self):
        """Calculate turnaround time in hours."""
        if self.reported_at and self.ordered_at:
            delta = self.reported_at - self.ordered_at
            return round(delta.total_seconds() / 3600, 1)
        return None

    @property
    def is_expired(self):
        """Check if the order has expired."""
        if self.expires_at:
            from datetime import date
            return date.today() > self.expires_at
        return False

    @property
    def days_until_expiry(self):
        """Days until expiration (negative if expired)."""
        if self.expires_at:
            from datetime import date
            delta = (self.expires_at - date.today()).days
            return delta
        return None

    def save(self, *args, **kwargs):
        if not self.order_number:
            # Generate order number based on category
            # LABORATORIO: L-0001, IMAGENES: I-0001, FUNCION_ORGANICA: FO-0001
            if self.category == ExamCategory.LABORATORIO:
                prefix = 'L'
            elif self.category == ExamCategory.IMAGENES:
                prefix = 'I'
            elif self.category == ExamCategory.FUNCION_ORGANICA:
                prefix = 'FO'
            else:
                prefix = 'TE'

            # Find last order with same prefix
            last_order = LabOrder.objects.filter(
                order_number__startswith=prefix
            ).order_by('-id').first()

            if last_order:
                try:
                    # Extract number after prefix (handle both "L-0001" and "L0001" formats)
                    num_str = last_order.order_number.replace(prefix, '').replace('-', '')
                    num = int(num_str) + 1
                except ValueError:
                    num = 1
            else:
                num = 1

            self.order_number = f"{prefix}-{num:04d}"

        # Set default expiration date (30 days from creation) if not provided
        if not self.expires_at and not self.pk:
            from datetime import date, timedelta
            self.expires_at = date.today() + timedelta(days=30)

        super().save(*args, **kwargs)

    @property
    def total_price(self):
        """Calculate total price of all exams in this order."""
        total = 0
        # From items (multiple exams)
        for item in self.items.all():
            total += float(item.exam.price) * item.quantity
        # Fallback to single exam field
        if total == 0 and self.exam:
            total = float(self.exam.price)
        return total

    @property
    def exam_list(self):
        """Get list of all exams in this order."""
        items = list(self.items.select_related('exam').all())
        if items:
            return [item.exam for item in items]
        elif self.exam:
            return [self.exam]
        return []


class LabOrderItemStatus(models.TextChoices):
    """Status choices for individual exam items."""
    PENDING = "PENDING", "Pendiente"
    IN_PROGRESS = "IN_PROGRESS", "En Progreso"
    COMPLETED = "COMPLETED", "Completado"
    REPORTED = "REPORTED", "Reportado"


class LabOrderItem(models.Model):
    """Individual exam item within a lab order (supports multiple exams per order)."""
    order = models.ForeignKey(
        LabOrder, on_delete=models.CASCADE,
        related_name='items', verbose_name="Orden"
    )
    exam = models.ForeignKey(
        MedicalExam, on_delete=models.PROTECT,
        related_name='order_items', verbose_name="Examen"
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="Cantidad")
    notes = models.TextField(blank=True, verbose_name="Notas del examen")

    # Individual item status
    status = models.CharField(
        max_length=20,
        choices=LabOrderItemStatus.choices,
        default=LabOrderItemStatus.PENDING,
        verbose_name="Estado"
    )

    # Sample collection (for lab)
    sample_collected = models.BooleanField(default=False, verbose_name="Muestra tomada")
    collected_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de toma")
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='samples_collected', verbose_name="Tomada por"
    )

    # Study completion (for imaging) - when technologist finishes taking images
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de estudio")
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='imaging_completed', verbose_name="Estudio realizado por"
    )

    # Report fields (for imaging/function) - filled by specialist
    technique = models.TextField(blank=True, verbose_name="Técnica Utilizada")
    findings = models.TextField(blank=True, verbose_name="Hallazgos")
    conclusion = models.TextField(blank=True, verbose_name="Conclusión")
    diagnostic_interpretation = models.TextField(blank=True, verbose_name="Interpretación Diagnóstica")

    # Validation (specialist signs off)
    reported_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de reporte")
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='imaging_reported', verbose_name="Reportado por"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Item de Orden"
        verbose_name_plural = "Items de Orden"
        ordering = ["created_at"]
        unique_together = ["order", "exam"]

    def __str__(self):
        return f"{self.order.order_number} - {self.exam.name}"

    @property
    def subtotal(self):
        return float(self.exam.price) * self.quantity

    @property
    def has_report(self):
        """Check if this item has a report filled."""
        return bool(self.findings or self.conclusion or self.diagnostic_interpretation)


class ImagingAttachment(models.Model):
    """Images/files uploaded by technologist for imaging orders."""
    order = models.ForeignKey(
        LabOrder, on_delete=models.CASCADE,
        related_name='attachments', verbose_name="Orden"
    )
    # Link to specific exam item (for multi-exam orders)
    order_item = models.ForeignKey(
        LabOrderItem, on_delete=models.CASCADE,
        related_name='attachments', verbose_name="Item de Orden",
        null=True, blank=True,
        help_text="Examen específico al que pertenece esta imagen"
    )
    file = models.FileField(
        upload_to='imaging/%Y/%m/%d/',
        verbose_name="Archivo"
    )
    file_name = models.CharField(max_length=255, verbose_name="Nombre del Archivo")
    file_type = models.CharField(max_length=50, blank=True, verbose_name="Tipo de Archivo")
    file_size = models.PositiveIntegerField(default=0, verbose_name="Tamaño (bytes)")
    description = models.CharField(max_length=200, blank=True, verbose_name="Descripción")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='uploaded_imaging', verbose_name="Subido por"
    )
    uploaded_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Subida")

    class Meta:
        verbose_name = "Archivo de Imagen"
        verbose_name_plural = "Archivos de Imágenes"
        ordering = ["-uploaded_at"]

    def __str__(self):
        if self.order_item:
            return f"{self.order.order_number} - {self.order_item.exam.name} - {self.file_name}"
        return f"{self.order.order_number} - {self.file_name}"


class LabParameter(models.Model):
    """Parameters/investigations within an exam (e.g., WBC, RBC for CBC)."""
    exam = models.ForeignKey(
        MedicalExam, on_delete=models.CASCADE,
        related_name='parameters', verbose_name="Examen"
    )
    name = models.CharField(max_length=100, verbose_name="Nombre del Parámetro")
    unit = models.CharField(max_length=30, blank=True, verbose_name="Unidad")
    reference_min = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True,
        verbose_name="Valor Mínimo de Referencia"
    )
    reference_max = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True,
        verbose_name="Valor Máximo de Referencia"
    )
    reference_text = models.CharField(
        max_length=100, blank=True,
        verbose_name="Referencia (texto)", help_text="Para valores no numéricos, ej: Negativo"
    )
    options = models.CharField(
        max_length=500, blank=True,
        verbose_name="Opciones predefinidas",
        help_text="Opciones separadas por coma, ej: Positivo,Negativo,Indeterminado"
    )
    order = models.PositiveIntegerField(default=0, verbose_name="Orden de visualización")
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Parámetro de Laboratorio"
        verbose_name_plural = "Parámetros de Laboratorio"
        ordering = ["exam", "order", "name"]
        unique_together = ["exam", "name"]

    def __str__(self):
        return f"{self.exam.name} - {self.name}"

    @property
    def reference_range(self):
        """Display reference range as string."""
        if self.reference_min is not None and self.reference_max is not None:
            return f"{self.reference_min} - {self.reference_max}"
        elif self.reference_text:
            return self.reference_text
        return ""

    @property
    def options_list(self):
        """Return options as a list."""
        if self.options:
            return [opt.strip() for opt in self.options.split(',') if opt.strip()]
        return []


class LabResult(models.Model):
    """Individual result for a parameter in a lab order."""
    order = models.ForeignKey(
        LabOrder, on_delete=models.CASCADE,
        related_name='results', verbose_name="Orden"
    )
    parameter = models.ForeignKey(
        LabParameter, on_delete=models.PROTECT,
        related_name='results', verbose_name="Parámetro"
    )
    value = models.CharField(max_length=100, blank=True, verbose_name="Resultado")
    value_numeric = models.DecimalField(
        max_digits=10, decimal_places=3, null=True, blank=True,
        verbose_name="Valor Numérico"
    )
    flag = models.CharField(
        max_length=20,
        choices=ResultFlag.choices,
        default=ResultFlag.NORMAL,
        verbose_name="Bandera"
    )
    notes = models.TextField(blank=True, verbose_name="Notas")
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='entered_lab_results', verbose_name="Ingresado por"
    )
    entered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Resultado de Laboratorio"
        verbose_name_plural = "Resultados de Laboratorio"
        ordering = ["order", "parameter__order"]
        unique_together = ["order", "parameter"]

    def __str__(self):
        return f"{self.order.order_number} - {self.parameter.name}: {self.value}"

    def save(self, *args, **kwargs):
        # Auto-calculate flag based on reference range
        if self.value_numeric is not None and self.parameter:
            if self.parameter.reference_min is not None and self.parameter.reference_max is not None:
                if self.value_numeric < self.parameter.reference_min or self.value_numeric > self.parameter.reference_max:
                    # Check if critical (very far from range - 50% deviation)
                    range_size = float(self.parameter.reference_max - self.parameter.reference_min)
                    if range_size > 0:
                        deviation = abs(float(self.value_numeric) - float(self.parameter.reference_min + self.parameter.reference_max) / 2)
                        if deviation > range_size:
                            self.flag = ResultFlag.CRITICAL
                        else:
                            self.flag = ResultFlag.ABNORMAL
                    else:
                        self.flag = ResultFlag.ABNORMAL
                else:
                    self.flag = ResultFlag.NORMAL
        super().save(*args, **kwargs)


class EventCategory(models.TextChoices):
    """Categories for calendar events."""
    MEETING = "MEETING", "Meeting"
    APPOINTMENT = "APPOINTMENT", "Appointment"
    TASK = "TASK", "Task"


class CalendarEvent(models.Model):
    """Model for hospital calendar events."""
    title = models.CharField(max_length=200, verbose_name="Título")
    category = models.CharField(
        max_length=20,
        choices=EventCategory.choices,
        default=EventCategory.MEETING,
        verbose_name="Categoría"
    )
    date = models.DateField(verbose_name="Fecha")
    start_time = models.TimeField(verbose_name="Hora de Inicio")
    end_time = models.TimeField(verbose_name="Hora de Fin")
    location = models.CharField(max_length=200, blank=True, verbose_name="Ubicación")
    description = models.TextField(blank=True, verbose_name="Descripción")
    custom_color = models.CharField(max_length=7, blank=True, verbose_name="Color personalizado")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_events",
        verbose_name="Creado por"
    )
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Evento de Calendario"
        verbose_name_plural = "Eventos de Calendario"
        ordering = ["date", "start_time"]

    def __str__(self):
        return f"{self.title} - {self.date}"

    @property
    def color(self):
        """Return custom color or default based on category."""
        if self.custom_color:
            return self.custom_color
        colors = {
            EventCategory.MEETING: "#22c55e",    # Green
            EventCategory.APPOINTMENT: "#3b82f6", # Blue
            EventCategory.TASK: "#eab308",        # Yellow
        }
        return colors.get(self.category, "#6b7280")


# ============ EMAIL MODELS ============

class EmailLabelType(models.TextChoices):
    PATIENT = "PATIENT", "Patient"
    ADMIN = "ADMIN", "Admin"
    LAB = "LAB", "Lab"
    PHARMACY = "PHARMACY", "Pharmacy"
    INSURANCE = "INSURANCE", "Insurance"


class EmailLabel(models.Model):
    """Custom email labels."""
    name = models.CharField(max_length=50)
    color = models.CharField(max_length=7, default="#3b82f6")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_labels")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['name', 'user']

    def __str__(self):
        return self.name


class EmailFolder(models.TextChoices):
    INBOX = "INBOX", "Inbox"
    SENT = "SENT", "Sent"
    DRAFT = "DRAFT", "Draft"
    BIN = "BIN", "Bin"
    ARCHIVE = "ARCHIVE", "Archive"


class Email(models.Model):
    """Internal email/message system."""
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sent_emails"
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_emails"
    )
    # For patient recipients (external emails)
    patient_recipient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_emails"
    )
    recipient_email = models.EmailField(blank=True, help_text="External email address for patients")
    recipient_name = models.CharField(max_length=200, blank=True)
    subject = models.CharField(max_length=255)
    body = models.TextField()
    folder = models.CharField(max_length=20, choices=EmailFolder.choices, default=EmailFolder.INBOX)
    is_read = models.BooleanField(default=False)
    is_starred = models.BooleanField(default=False)
    is_important = models.BooleanField(default=False)
    labels = models.ManyToManyField(EmailLabel, blank=True, related_name="emails")
    parent_email = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name="replies")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} - {self.sender}"

    def get_recipient_display(self):
        """Get recipient display name."""
        if self.recipient:
            return self.recipient.get_full_name() or self.recipient.email
        elif self.patient_recipient:
            return f"{self.patient_recipient.first_name} {self.patient_recipient.last_name}"
        elif self.recipient_name:
            return self.recipient_name
        return self.recipient_email or "Unknown"


# ============ CHAT MODELS ============

class Conversation(models.Model):
    """Chat conversation between users."""
    name = models.CharField(max_length=100, blank=True)  # For group chats
    is_group = models.BooleanField(default=False)
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="conversations")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        if self.is_group and self.name:
            return self.name
        return f"Conversation {self.id}"

    def get_other_participant(self, user):
        """Get the other participant in a 1-on-1 conversation."""
        return self.participants.exclude(id=user.id).first()

    def get_last_message(self):
        return self.messages.order_by('-created_at').first()

    def get_unread_count(self, user):
        return self.messages.filter(is_read=False).exclude(sender=user).count()


class ChatMessage(models.Model):
    """Individual chat message."""
    MESSAGE_TYPES = [
        ('text', 'Texto'),
        ('image', 'Imagen'),
        ('document', 'Documento'),
        ('audio', 'Audio'),
        ('video', 'Video'),
    ]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="chat_messages")
    content = models.TextField(blank=True)
    message_type = models.CharField(max_length=20, choices=MESSAGE_TYPES, default='text')
    attachment = models.FileField(upload_to='chat_attachments/%Y/%m/', blank=True, null=True)
    attachment_name = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    hidden_for = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="hidden_chat_messages")
    group_id = models.CharField(max_length=40, blank=True, default="")  # imagenes enviadas juntas (album)
    deleted = models.BooleanField(default=False)  # eliminado para todos (muestra "Se elimino")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender}: {self.content[:50] if self.content else self.attachment_name}"


class ConversationSetting(models.Model):
    """Preferencias por-usuario de una conversacion (silenciar / bloquear)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversation_settings")
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="settings")
    muted = models.BooleanField(default=False)
    blocked = models.BooleanField(default=False)
    favorite = models.BooleanField(default=False)
    archived = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "conversation")

    def __str__(self):
        return f"{self.user} · conv {self.conversation_id} (muted={self.muted}, blocked={self.blocked})"


# ============ SURVEY MODELS ============

class SurveyStatus(models.TextChoices):
    DRAFT = "DRAFT", "Borrador"
    ACTIVE = "ACTIVE", "Activa"
    CLOSED = "CLOSED", "Cerrada"
    ARCHIVED = "ARCHIVED", "Archivada"


class SurveyTargetAudience(models.TextChoices):
    PATIENTS = "PATIENTS", "Pacientes"
    STAFF = "STAFF", "Personal"
    ALL = "ALL", "Todos"


class Survey(models.Model):
    """Survey/Encuesta model for collecting feedback."""
    title = models.CharField(max_length=200, verbose_name="Titulo")
    description = models.TextField(blank=True, verbose_name="Descripcion")
    department = models.ForeignKey(
        "departments.Department",
        on_delete=models.CASCADE,
        related_name="surveys",
        verbose_name="Departamento",
        null=True,
        blank=True,
        help_text="Si es nulo, la encuesta es global para todos los departamentos"
    )
    status = models.CharField(
        max_length=20,
        choices=SurveyStatus.choices,
        default=SurveyStatus.DRAFT,
        verbose_name="Estado"
    )
    target_audience = models.CharField(
        max_length=20,
        choices=SurveyTargetAudience.choices,
        default=SurveyTargetAudience.PATIENTS,
        verbose_name="Audiencia Objetivo"
    )
    start_date = models.DateField(verbose_name="Fecha de Inicio")
    end_date = models.DateField(verbose_name="Fecha de Fin")
    target_responses = models.PositiveIntegerField(
        default=100,
        verbose_name="Meta de Respuestas"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_surveys",
        verbose_name="Creado por"
    )
    is_active = models.BooleanField(default=True)
    # Configuration settings
    anonymous_responses = models.BooleanField(default=False, verbose_name="Respuestas Anónimas")
    show_progress = models.BooleanField(default=True, verbose_name="Mostrar Progreso")
    allow_editing = models.BooleanField(default=False, verbose_name="Permitir Edición")
    # Distribution channels
    distribution_email = models.BooleanField(default=True, verbose_name="Distribución por Email")
    distribution_sms = models.BooleanField(default=False, verbose_name="Distribución por SMS")
    distribution_kiosk = models.BooleanField(default=True, verbose_name="Distribución en Kiosco")
    distribution_app = models.BooleanField(default=True, verbose_name="Distribución en App")
    # Scheduling
    scheduled_publish_date = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Publicación Programada")
    # Target specific employees
    target_employees = models.ManyToManyField(
        "staff.MedicalStaff",
        blank=True,
        related_name="targeted_surveys",
        verbose_name="Empleados Específicos",
        help_text="Si se seleccionan empleados, la encuesta solo será visible para ellos"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Encuesta"
        verbose_name_plural = "Encuestas"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def response_count(self):
        return self.responses.count()

    @property
    def completion_rate(self):
        if self.target_responses <= 0:
            return 0
        return min(100, round((self.response_count / self.target_responses) * 100))

    @property
    def average_rating(self):
        from django.db.models import Avg
        avg = self.responses.aggregate(avg=Avg('rating'))['avg']
        return round(avg, 1) if avg else None

    @property
    def days_remaining(self):
        from datetime import date
        if self.end_date:
            delta = (self.end_date - date.today()).days
            return max(0, delta)
        return None


class SurveyQuestionType(models.TextChoices):
    RATING = "rating", "Calificación (1-5 estrellas)"
    TEXT = "text", "Texto libre"
    MULTIPLE = "multiple", "Opción múltiple"
    YESNO = "yesno", "Sí/No"


class SurveyQuestion(models.Model):
    """Question within a survey."""
    survey = models.ForeignKey(
        Survey,
        on_delete=models.CASCADE,
        related_name="questions",
        verbose_name="Encuesta"
    )
    question_text = models.CharField(max_length=500, verbose_name="Texto de la Pregunta")
    question_type = models.CharField(
        max_length=20,
        choices=SurveyQuestionType.choices,
        default=SurveyQuestionType.RATING,
        verbose_name="Tipo de Pregunta"
    )
    is_required = models.BooleanField(default=True, verbose_name="Requerida")
    options = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Opciones",
        help_text="Lista de opciones para preguntas de opción múltiple"
    )
    order = models.PositiveIntegerField(default=0, verbose_name="Orden")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Pregunta de Encuesta"
        verbose_name_plural = "Preguntas de Encuestas"
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.survey.title} - Q{self.order}: {self.question_text[:50]}"


class SurveyResponse(models.Model):
    """Individual response to a survey."""
    survey = models.ForeignKey(
        Survey,
        on_delete=models.CASCADE,
        related_name="responses",
        verbose_name="Encuesta"
    )
    respondent_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Nombre del Encuestado"
    )
    respondent_email = models.EmailField(
        blank=True,
        verbose_name="Email del Encuestado"
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="survey_responses",
        verbose_name="Paciente"
    )
    rating = models.PositiveSmallIntegerField(
        choices=[(i, str(i)) for i in range(1, 6)],
        verbose_name="Calificacion"
    )
    comment = models.TextField(blank=True, verbose_name="Comentario")
    is_anonymous = models.BooleanField(default=False, verbose_name="Anonimo")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Respuesta de Encuesta"
        verbose_name_plural = "Respuestas de Encuestas"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Respuesta a {self.survey.title} - {self.rating}/5"

    @property
    def respondent_display_name(self):
        if self.is_anonymous:
            return "Anonimo"
        if self.patient:
            return f"{self.patient.first_name} {self.patient.last_name}"
        return self.respondent_name or "Desconocido"


# ============ PRESCRIPTION MODELS ============

class PrescriptionType(models.TextChoices):
    STANDARD = "STANDARD", "Estandar"
    CONTROLLED = "CONTROLLED", "Controlada"
    EMERGENCY = "EMERGENCY", "Emergencia"


class PrescriptionFormat(models.TextChoices):
    ELECTRONIC = "ELECTRONIC", "Electronica"
    PRINT = "PRINT", "Impresa"
    BOTH = "BOTH", "Ambas"


class MedicationFrequency(models.TextChoices):
    ONCE_DAILY = "ONCE_DAILY", "Una vez al dia"
    TWICE_DAILY = "TWICE_DAILY", "Dos veces al dia"
    THREE_TIMES_DAILY = "THREE_TIMES_DAILY", "Tres veces al dia"
    FOUR_TIMES_DAILY = "FOUR_TIMES_DAILY", "Cuatro veces al dia"
    EVERY_8_HOURS = "EVERY_8_HOURS", "Cada 8 horas"
    EVERY_12_HOURS = "EVERY_12_HOURS", "Cada 12 horas"
    EVERY_6_HOURS = "EVERY_6_HOURS", "Cada 6 horas"
    AS_NEEDED = "AS_NEEDED", "Segun necesidad"
    AT_BEDTIME = "AT_BEDTIME", "Al acostarse"
    WITH_MEALS = "WITH_MEALS", "Con las comidas"


class MedicationRoute(models.TextChoices):
    ORAL = "ORAL", "Oral"
    TOPICAL = "TOPICAL", "Topica"
    INJECTION = "INJECTION", "Inyeccion"
    INHALATION = "INHALATION", "Inhalacion"
    SUBLINGUAL = "SUBLINGUAL", "Sublingual"
    RECTAL = "RECTAL", "Rectal"
    OPHTHALMIC = "OPHTHALMIC", "Oftalmica"
    OTIC = "OTIC", "Otica"
    NASAL = "NASAL", "Nasal"
    TRANSDERMAL = "TRANSDERMAL", "Transdermica"


class DurationUnit(models.TextChoices):
    DAYS = "DAYS", "Dias"
    WEEKS = "WEEKS", "Semanas"
    MONTHS = "MONTHS", "Meses"


class Prescription(models.Model):
    """Medical prescription model."""
    prescription_number = models.CharField(
        max_length=20,
        unique=True,
        verbose_name="Numero de Prescripcion"
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.PROTECT,
        related_name="prescriptions",
        verbose_name="Paciente"
    )
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.PROTECT,
        related_name="prescriptions",
        verbose_name="Doctor"
    )
    medical_record = models.ForeignKey(
        "records.MedicalRecord",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="prescriptions",
        verbose_name="Historia Clinica"
    )
    appointment = models.ForeignKey(
        "appointments.Appointment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="prescriptions",
        verbose_name="Cita"
    )
    date = models.DateField(verbose_name="Fecha de Prescripcion")
    prescription_type = models.CharField(
        max_length=20,
        choices=PrescriptionType.choices,
        default=PrescriptionType.STANDARD,
        verbose_name="Tipo de Prescripcion"
    )
    diagnosis = models.TextField(blank=True, verbose_name="Diagnostico")
    notes_for_pharmacist = models.TextField(
        blank=True,
        verbose_name="Notas para el Farmaceutico"
    )
    prescription_format = models.CharField(
        max_length=20,
        choices=PrescriptionFormat.choices,
        default=PrescriptionFormat.ELECTRONIC,
        verbose_name="Formato de Prescripcion"
    )
    notify_patient = models.BooleanField(default=True, verbose_name="Notificar al Paciente")
    is_urgent = models.BooleanField(default=False, verbose_name="Urgente")
    is_active = models.BooleanField(default=True, verbose_name="Activa")
    hidden_in_app = models.BooleanField(default=False, verbose_name="Oculta en la app del paciente")
    is_hospitalized = models.BooleanField(default=False, verbose_name="Paciente Hospitalizado")
    room_allotment = models.ForeignKey(
        "rooms.RoomAllotment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="prescriptions",
        verbose_name="Asignacion de Habitacion"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Prescripcion"
        verbose_name_plural = "Prescripciones"
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"{self.prescription_number} - {self.patient}"

    def save(self, *args, **kwargs):
        if not self.prescription_number:
            # Generate prescription number like RX-2026-00001
            from datetime import date
            year = date.today().year
            last = Prescription.objects.filter(
                prescription_number__startswith=f"RX-{year}-"
            ).order_by('-prescription_number').first()
            if last:
                try:
                    num = int(last.prescription_number.split('-')[-1]) + 1
                except ValueError:
                    num = 1
            else:
                num = 1
            self.prescription_number = f"RX-{year}-{num:05d}"
        super().save(*args, **kwargs)

    @property
    def refills_remaining(self):
        total = 0
        for med in self.medications.all():
            if med.allow_refills:
                total += med.refills_remaining
        return total

    @property
    def expiration_date(self):
        from datetime import timedelta
        # Prescription expires after max medication duration
        max_duration_days = 0
        for med in self.medications.all():
            if med.duration_unit == DurationUnit.DAYS:
                days = med.duration_value
            elif med.duration_unit == DurationUnit.WEEKS:
                days = med.duration_value * 7
            else:  # MONTHS
                days = med.duration_value * 30
            if days > max_duration_days:
                max_duration_days = days
        return self.date + timedelta(days=max_duration_days) if max_duration_days > 0 else self.date


class PrescriptionMedication(models.Model):
    """Individual medication in a prescription."""
    prescription = models.ForeignKey(
        Prescription,
        on_delete=models.CASCADE,
        related_name="medications",
        verbose_name="Prescripcion"
    )
    name = models.CharField(max_length=200, verbose_name="Nombre del Medicamento")
    dosage = models.CharField(max_length=100, verbose_name="Dosis")
    route = models.CharField(
        max_length=20,
        choices=MedicationRoute.choices,
        default=MedicationRoute.ORAL,
        verbose_name="Via de Administracion"
    )
    frequency = models.CharField(
        max_length=30,
        choices=MedicationFrequency.choices,
        default=MedicationFrequency.ONCE_DAILY,
        verbose_name="Frecuencia"
    )
    duration_value = models.PositiveIntegerField(default=30, verbose_name="Duracion")
    duration_unit = models.CharField(
        max_length=10,
        choices=DurationUnit.choices,
        default=DurationUnit.DAYS,
        verbose_name="Unidad de Duracion"
    )
    special_instructions = models.TextField(
        blank=True,
        verbose_name="Instrucciones Especiales"
    )
    allow_refills = models.BooleanField(default=False, verbose_name="Permitir Refills")
    refills_allowed = models.PositiveIntegerField(default=0, verbose_name="Refills Permitidos")
    refills_used = models.PositiveIntegerField(default=0, verbose_name="Refills Usados")
    order = models.PositiveIntegerField(default=0, verbose_name="Orden")

    class Meta:
        verbose_name = "Medicamento de Prescripcion"
        verbose_name_plural = "Medicamentos de Prescripcion"
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.name} {self.dosage}"

    @property
    def refills_remaining(self):
        return max(0, self.refills_allowed - self.refills_used)

    @property
    def frequency_display(self):
        return self.get_frequency_display()


class PrescriptionTemplate(models.Model):
    """Saved prescription templates for common prescriptions."""
    name = models.CharField(max_length=200, verbose_name="Nombre de Plantilla")
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.CASCADE,
        related_name="prescription_templates",
        verbose_name="Doctor"
    )
    diagnosis = models.TextField(blank=True, verbose_name="Diagnostico")
    notes_for_pharmacist = models.TextField(blank=True, verbose_name="Notas")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Plantilla de Prescripcion"
        verbose_name_plural = "Plantillas de Prescripcion"
        ordering = ["name"]

    def __str__(self):
        return self.name


class PrescriptionTemplateMedication(models.Model):
    """Medication in a prescription template."""
    template = models.ForeignKey(
        PrescriptionTemplate,
        on_delete=models.CASCADE,
        related_name="medications",
        verbose_name="Plantilla"
    )
    name = models.CharField(max_length=200, verbose_name="Nombre del Medicamento")
    dosage = models.CharField(max_length=100, verbose_name="Dosis")
    route = models.CharField(
        max_length=20,
        choices=MedicationRoute.choices,
        default=MedicationRoute.ORAL
    )
    frequency = models.CharField(
        max_length=30,
        choices=MedicationFrequency.choices,
        default=MedicationFrequency.ONCE_DAILY
    )
    duration_value = models.PositiveIntegerField(default=30)
    duration_unit = models.CharField(
        max_length=10,
        choices=DurationUnit.choices,
        default=DurationUnit.DAYS
    )
    special_instructions = models.TextField(blank=True)
    allow_refills = models.BooleanField(default=False)
    refills_allowed = models.PositiveIntegerField(default=0)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.name} {self.dosage}"


# ============ HOSPITAL MEDICATION TEMPLATE MODELS ============

class HospitalMedicationTemplate(models.Model):
    """Plantillas de medicamentos para ordenes hospitalarias."""
    name = models.CharField(max_length=200, verbose_name="Nombre de Plantilla")
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.CASCADE,
        related_name="hospital_medication_templates",
        verbose_name="Doctor"
    )
    diagnosis = models.TextField(blank=True, verbose_name="Diagnostico")
    notes = models.TextField(blank=True, verbose_name="Notas")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Plantilla de Medicamento Hospitalario"
        verbose_name_plural = "Plantillas de Medicamentos Hospitalarios"
        ordering = ["name"]

    def __str__(self):
        return self.name


class HospitalMedicationTemplateMedication(models.Model):
    """Medicamento individual en una plantilla hospitalaria."""
    template = models.ForeignKey(
        HospitalMedicationTemplate,
        on_delete=models.CASCADE,
        related_name="medications",
        verbose_name="Plantilla"
    )
    name = models.CharField(max_length=200, verbose_name="Nombre del Medicamento")
    dosage = models.CharField(max_length=100, verbose_name="Dosis")
    route = models.CharField(
        max_length=20,
        choices=MedicationRoute.choices,
        default=MedicationRoute.ORAL,
        verbose_name="Via"
    )
    frequency = models.CharField(
        max_length=30,
        choices=MedicationFrequency.choices,
        default=MedicationFrequency.ONCE_DAILY,
        verbose_name="Frecuencia"
    )
    duration_value = models.PositiveIntegerField(default=3, verbose_name="Duracion")
    duration_unit = models.CharField(
        max_length=10,
        choices=DurationUnit.choices,
        default=DurationUnit.DAYS,
        verbose_name="Unidad"
    )
    special_instructions = models.TextField(blank=True, verbose_name="Instrucciones especiales")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Medicamento de Plantilla Hospitalaria"
        verbose_name_plural = "Medicamentos de Plantilla Hospitalaria"

    def __str__(self):
        return f"{self.name} {self.dosage}"


# ============ DOCTOR REVIEW MODELS ============

class ReviewStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    APPROVED = "APPROVED", "Aprobada"
    FLAGGED = "FLAGGED", "Marcada"
    HIDDEN = "HIDDEN", "Oculta"


class DoctorReview(models.Model):
    """Patient reviews for doctors."""
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.CASCADE,
        related_name="reviews",
        verbose_name="Doctor"
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doctor_reviews",
        verbose_name="Paciente"
    )
    reviewer_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Nombre del Revisor"
    )
    title = models.CharField(max_length=200, verbose_name="Titulo")
    rating = models.PositiveSmallIntegerField(
        choices=[(i, str(i)) for i in range(1, 6)],
        verbose_name="Calificacion"
    )
    comment = models.TextField(verbose_name="Comentario")
    status = models.CharField(
        max_length=20,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
        verbose_name="Estado"
    )
    is_verified_patient = models.BooleanField(
        default=False,
        verbose_name="Paciente Verificado"
    )
    helpful_count = models.PositiveIntegerField(default=0, verbose_name="Votos Utiles")

    # Doctor response
    response = models.TextField(blank=True, verbose_name="Respuesta del Doctor")
    response_date = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Respuesta")
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doctor_review_responses",
        verbose_name="Respondido por"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Resena de Doctor"
        verbose_name_plural = "Resenas de Doctores"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} - {self.doctor} ({self.rating}/5)"

    @property
    def has_response(self):
        return bool(self.response)

    @property
    def reviewer_display_name(self):
        if self.patient:
            return f"{self.patient.first_name} {self.patient.last_name}"
        return self.reviewer_name or "Anonimo"


class NurseReview(models.Model):
    """Patient reviews for nurses."""
    nurse = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.CASCADE,
        related_name="nurse_reviews",
        verbose_name="Enfermera"
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="nurse_reviews",
        verbose_name="Paciente"
    )
    reviewer_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Nombre del Revisor"
    )
    title = models.CharField(max_length=200, verbose_name="Titulo", blank=True)
    rating = models.PositiveSmallIntegerField(
        choices=[(i, str(i)) for i in range(1, 6)],
        verbose_name="Calificacion"
    )
    comment = models.TextField(verbose_name="Comentario", blank=True)
    status = models.CharField(
        max_length=20,
        choices=ReviewStatus.choices,
        default=ReviewStatus.APPROVED,
        verbose_name="Estado"
    )
    is_verified_patient = models.BooleanField(
        default=False,
        verbose_name="Paciente Verificado"
    )
    helpful_count = models.PositiveIntegerField(default=0, verbose_name="Votos Utiles")

    # Nurse response
    response = models.TextField(blank=True, verbose_name="Respuesta")
    response_date = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Respuesta")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Resena de Enfermera"
        verbose_name_plural = "Resenas de Enfermeras"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.nurse} - {self.rating}/5"

    @property
    def has_response(self):
        return bool(self.response)

    @property
    def reviewer_display_name(self):
        if self.patient:
            return f"{self.patient.first_name} {self.patient.last_name}"
        return self.reviewer_name or "Anonimo"


class ClinicReviewCategory(models.TextChoices):
    GENERAL = "GENERAL", "General"
    WAIT_TIMES = "WAIT_TIMES", "Tiempos de Espera"
    STAFF = "STAFF", "Personal"
    CLEANLINESS = "CLEANLINESS", "Limpieza"
    FOLLOW_UP = "FOLLOW_UP", "Seguimiento"
    PROFESSIONALISM = "PROFESSIONALISM", "Profesionalismo"


class ClinicReviewService(models.TextChoices):
    OUTPATIENT = "OUTPATIENT", "Ambulatorio"
    EMERGENCY = "EMERGENCY", "Emergencias"
    SPECIALIST = "SPECIALIST", "Especialista"
    INPATIENT = "INPATIENT", "Hospitalizacion"


class ClinicReview(models.Model):
    """Patient reviews about the clinic/hospital in general."""
    title = models.CharField(max_length=200, verbose_name="Titulo")
    reviewer_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Nombre del Revisor"
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="clinic_reviews",
        verbose_name="Paciente"
    )
    rating = models.PositiveSmallIntegerField(
        choices=[(i, str(i)) for i in range(1, 6)],
        verbose_name="Calificacion"
    )
    comment = models.TextField(verbose_name="Comentario")
    category = models.CharField(
        max_length=20,
        choices=ClinicReviewCategory.choices,
        default=ClinicReviewCategory.GENERAL,
        verbose_name="Categoria"
    )
    service_type = models.CharField(
        max_length=20,
        choices=ClinicReviewService.choices,
        default=ClinicReviewService.OUTPATIENT,
        verbose_name="Tipo de Servicio"
    )
    status = models.CharField(
        max_length=20,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
        verbose_name="Estado"
    )
    helpful_count = models.PositiveIntegerField(default=0, verbose_name="Votos Utiles")

    # Admin response
    response = models.TextField(blank=True, verbose_name="Respuesta")
    response_date = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Respuesta")
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="clinic_review_responses",
        verbose_name="Respondido por"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Resena de Clinica"
        verbose_name_plural = "Resenas de Clinica"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.rating}/5)"

    @property
    def has_response(self):
        return bool(self.response)

    @property
    def reviewer_display_name(self):
        if self.patient:
            return f"{self.patient.first_name} {self.patient.last_name}"
        return self.reviewer_name or "Anonimo"


class NotificationType(models.TextChoices):
    APPOINTMENT = 'appointment', 'Cita'
    MESSAGE = 'message', 'Mensaje'
    PATIENT = 'patient', 'Paciente'
    SYSTEM = 'system', 'Sistema'
    ALERT = 'alert', 'Alerta'
    INVENTORY = 'inventory', 'Inventario'
    PAYMENT = 'payment', 'Pago'
    ON_CALL_ROOM = 'on_call_room', 'Sala de Guardia'


class Notification(models.Model):
    """Model for system notifications."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="Usuario"
    )
    title = models.CharField(max_length=255, verbose_name="Título")
    message = models.TextField(verbose_name="Mensaje")
    notification_type = models.CharField(
        max_length=20,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM,
        verbose_name="Tipo"
    )
    icon = models.CharField(max_length=50, default="bell", verbose_name="Icono")
    link = models.CharField(max_length=255, blank=True, verbose_name="Enlace")
    is_read = models.BooleanField(default=False, verbose_name="Leída")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")

    class Meta:
        verbose_name = "Notificación"
        verbose_name_plural = "Notificaciones"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} - {self.user.username}"

    @classmethod
    def create_notification(cls, user, title, message, notification_type=NotificationType.SYSTEM, icon="bell", link=""):
        """Helper method to create notifications."""
        return cls.objects.create(
            user=user,
            title=title,
            message=message,
            notification_type=notification_type,
            icon=icon,
            link=link
        )


class DoctorNote(models.Model):
    """Clinical notes written by doctors."""
    NOTE_TYPE_CHOICES = [
        ('consulta', 'Consulta'),
        ('evolucion', 'Evolucion'),
        ('diagnostico', 'Diagnostico'),
        ('tratamiento', 'Tratamiento'),
        ('observacion', 'Observacion'),
    ]

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        related_name="doctor_notes",
        verbose_name="Paciente"
    )
    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.CASCADE,
        related_name="clinical_notes",
        verbose_name="Doctor"
    )
    note_type = models.CharField(
        max_length=20,
        choices=NOTE_TYPE_CHOICES,
        default='consulta',
        verbose_name="Tipo de Nota"
    )
    content = models.TextField(verbose_name="Contenido")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creacion")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Fecha de Actualizacion")

    class Meta:
        verbose_name = "Nota Clinica"
        verbose_name_plural = "Notas Clinicas"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["patient", "created_at"]),
            models.Index(fields=["doctor"]),
        ]

    def __str__(self):
        return f"{self.get_note_type_display()} - {self.patient} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"


class DoctorTask(models.Model):
    """Tasks for doctors."""
    PRIORITY_CHOICES = [
        ('high', 'Alta'),
        ('medium', 'Media'),
        ('low', 'Baja'),
    ]

    doctor = models.ForeignKey(
        "staff.MedicalStaff",
        on_delete=models.CASCADE,
        related_name="tasks",
        verbose_name="Doctor"
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doctor_tasks",
        verbose_name="Paciente"
    )
    title = models.CharField(max_length=255, verbose_name="Titulo")
    description = models.TextField(blank=True, verbose_name="Descripcion")
    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default='medium',
        verbose_name="Prioridad"
    )
    due_date = models.DateTimeField(null=True, blank=True, verbose_name="Fecha Limite")
    completed = models.BooleanField(default=False, verbose_name="Completada")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Completado")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creacion")

    class Meta:
        verbose_name = "Tarea del Doctor"
        verbose_name_plural = "Tareas del Doctor"
        ordering = ["completed", "due_date", "-priority"]
        indexes = [
            models.Index(fields=["doctor", "completed"]),
            models.Index(fields=["due_date"]),
        ]

    def __str__(self):
        return f"{self.title} - {self.doctor}"


class SupportTicketStatus(models.TextChoices):
    OPEN = "OPEN", "Abierto"
    IN_PROGRESS = "IN_PROGRESS", "En Progreso"
    RESOLVED = "RESOLVED", "Resuelto"
    CLOSED = "CLOSED", "Cerrado"


class SupportTicketPriority(models.TextChoices):
    LOW = "LOW", "Baja"
    MEDIUM = "MEDIUM", "Media"
    HIGH = "HIGH", "Alta"


class SupportTicketCategory(models.TextChoices):
    TECHNICAL = "technical", "Problema Técnico"
    ACCOUNT = "account", "Gestión de Cuenta"
    PATIENTS = "patients", "Pacientes"
    APPOINTMENTS = "appointments", "Citas"
    FEATURE = "feature", "Solicitud de Función"
    OTHER = "other", "Otro"


class SupportTicket(models.Model):
    """Support ticket model for doctor/staff support requests."""

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_tickets",
        verbose_name="Creado Por"
    )
    subject = models.CharField(max_length=255, verbose_name="Asunto")
    category = models.CharField(
        max_length=20,
        choices=SupportTicketCategory.choices,
        default=SupportTicketCategory.OTHER,
        verbose_name="Categoría"
    )
    priority = models.CharField(
        max_length=10,
        choices=SupportTicketPriority.choices,
        default=SupportTicketPriority.MEDIUM,
        verbose_name="Prioridad"
    )
    description = models.TextField(verbose_name="Descripción")
    attachment = models.ImageField(upload_to='support/attachments/', null=True, blank=True, verbose_name="Adjunto")
    status = models.CharField(
        max_length=15,
        choices=SupportTicketStatus.choices,
        default=SupportTicketStatus.OPEN,
        verbose_name="Estado"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Última Actualización")
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de Resolución")
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_tickets",
        verbose_name="Resuelto Por"
    )
    resolution_notes = models.TextField(blank=True, verbose_name="Notas de Resolución")

    class Meta:
        verbose_name = "Ticket de Soporte"
        verbose_name_plural = "Tickets de Soporte"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["created_by", "status"]),
            models.Index(fields=["status"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return f"T-{self.id}: {self.subject}"


class SupportTicketMessage(models.Model):
    """Message in a support ticket conversation."""
    ticket = models.ForeignKey(
        'SupportTicket',
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='support_messages',
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Msg #{self.id} en T-{self.ticket_id}"


class SupportFAQ(models.Model):
    """FAQ entry created by admin for all roles to view."""
    ROLE_CHOICES = [
        ('', 'Todos los roles'),
        ('NURSE', 'Enfermera'),
        ('DOCTOR', 'Doctor'),
        ('TECHNICIAN', 'Tecnólogo'),
        ('RECEPTION', 'Recepción'),
    ]
    question = models.CharField(max_length=300, verbose_name="Pregunta")
    answer = models.TextField(verbose_name="Respuesta")
    category = models.CharField(max_length=100, blank=True, verbose_name="Categoría")
    target_role = models.CharField(max_length=20, blank=True, choices=ROLE_CHOICES, default='', verbose_name="Rol destino")
    order = models.PositiveIntegerField(default=0, verbose_name="Orden")
    is_active = models.BooleanField(default=True, verbose_name="Activa")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="created_faqs",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Pregunta Frecuente"
        verbose_name_plural = "Preguntas Frecuentes"
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.question


class Caja(models.Model):
    """Model for reception cash registers/windows."""
    number = models.PositiveIntegerField(unique=True, verbose_name="Numero de Caja")
    name = models.CharField(max_length=100, blank=True, verbose_name="Nombre")
    description = models.TextField(blank=True, verbose_name="Descripcion")
    is_active = models.BooleanField(default=True, verbose_name="Activa")
    location = models.CharField(max_length=200, blank=True, verbose_name="Ubicacion")
    department = models.ForeignKey(
        "departments.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cajas",
        verbose_name="Departamento"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Caja"
        verbose_name_plural = "Cajas"
        ordering = ["number"]

    def __str__(self):
        if self.name:
            return f"Caja {self.number} - {self.name}"
        return f"Caja {self.number}"

    @property
    def current_assignment(self):
        """Get current active assignment for this caja."""
        from django.utils import timezone
        return self.assignments.filter(
            is_active=True,
            date=timezone.now().date()
        ).first()


class CajaAssignment(models.Model):
    """Model for tracking which user is assigned to which caja."""
    caja = models.ForeignKey(
        Caja,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name="Caja"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="caja_assignments",
        verbose_name="Usuario"
    )
    date = models.DateField(verbose_name="Fecha")
    start_time = models.TimeField(verbose_name="Hora de Inicio")
    end_time = models.TimeField(null=True, blank=True, verbose_name="Hora de Fin")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    patients_attended = models.PositiveIntegerField(default=0, verbose_name="Pacientes Atendidos")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Asignacion de Caja"
        verbose_name_plural = "Asignaciones de Caja"
        ordering = ["-date", "-start_time"]
        indexes = [
            models.Index(fields=["caja", "date", "is_active"]),
            models.Index(fields=["user", "date"]),
        ]

    def __str__(self):
        return f"{self.user.get_full_name()} - Caja {self.caja.number} ({self.date})"


class PharmacyTicketStatus(models.TextChoices):
    """Status choices for pharmacy queue tickets."""
    WAITING = "WAITING", "En Espera"
    CALLING = "CALLING", "Llamando"
    ATTENDING = "ATTENDING", "Atendiendo"
    DISPENSED = "DISPENSED", "Despachado"
    CANCELLED = "CANCELLED", "Cancelado"
    NO_SHOW = "NO_SHOW", "No se presento"


class PharmacyTicket(models.Model):
    """Model for pharmacy waiting queue tickets."""
    ticket_number = models.CharField(max_length=20, verbose_name="Numero de Ticket")
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        related_name="pharmacy_tickets",
        verbose_name="Paciente"
    )
    prescription = models.ForeignKey(
        Prescription,
        on_delete=models.CASCADE,
        related_name="pharmacy_tickets",
        verbose_name="Prescripcion"
    )
    status = models.CharField(
        max_length=20,
        choices=PharmacyTicketStatus.choices,
        default=PharmacyTicketStatus.WAITING,
        verbose_name="Estado"
    )
    checked_in_at = models.DateTimeField(auto_now_add=True, verbose_name="Hora de Check-in")
    called_at = models.DateTimeField(null=True, blank=True, verbose_name="Hora de Llamada")
    attended_at = models.DateTimeField(null=True, blank=True, verbose_name="Hora de Atencion")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Hora de Finalizacion")
    attended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attended_pharmacy_tickets",
        verbose_name="Atendido por"
    )
    assigned_room = models.ForeignKey(
        "departments.DepartmentRoom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pharmacy_tickets",
        verbose_name="Area de Atencion"
    )
    notes = models.TextField(blank=True, verbose_name="Notas")
    date = models.DateField(auto_now_add=True, verbose_name="Fecha")

    class Meta:
        verbose_name = "Ticket de Farmacia"
        verbose_name_plural = "Tickets de Farmacia"
        ordering = ["checked_in_at"]
        indexes = [
            models.Index(fields=["date", "status"]),
            models.Index(fields=["prescription"]),
        ]

    def __str__(self):
        return f"F-{self.ticket_number}"

    @classmethod
    def generate_ticket_number(cls):
        """Generate next ticket number for today."""
        from django.utils import timezone
        today = timezone.now().date()
        last_ticket = cls.objects.filter(date=today).order_by("-ticket_number").first()

        if last_ticket:
            try:
                last_num = int(last_ticket.ticket_number)
                return str(last_num + 1).zfill(3)
            except ValueError:
                pass
        return "001"


class PharmacySale(models.Model):
    """Model for pharmacy sales."""
    sale_number = models.CharField(max_length=20, unique=True, verbose_name="Numero de Venta")
    ticket = models.OneToOneField(
        PharmacyTicket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sale",
        verbose_name="Ticket"
    )
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pharmacy_sales",
        verbose_name="Paciente"
    )
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Subtotal")
    tax = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="Impuesto")
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="Descuento")
    total = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Total")
    payment_method = models.CharField(max_length=20, default="CASH", verbose_name="Metodo de Pago")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="pharmacy_sales",
        verbose_name="Creado por"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Venta")

    class Meta:
        verbose_name = "Venta de Farmacia"
        verbose_name_plural = "Ventas de Farmacia"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Venta {self.sale_number}"

    @classmethod
    def generate_sale_number(cls):
        """Generate next sale number."""
        from datetime import date
        today = date.today()
        prefix = f"VF-{today.strftime('%Y%m%d')}-"
        last_sale = cls.objects.filter(sale_number__startswith=prefix).order_by("-sale_number").first()
        if last_sale:
            try:
                last_num = int(last_sale.sale_number.split("-")[-1])
                return f"{prefix}{str(last_num + 1).zfill(4)}"
            except ValueError:
                pass
        return f"{prefix}0001"


class PharmacySaleItem(models.Model):
    """Model for items in a pharmacy sale."""
    sale = models.ForeignKey(
        PharmacySale,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Venta"
    )
    product = models.ForeignKey(
        PharmacyProduct,
        on_delete=models.PROTECT,
        related_name="sale_items",
        verbose_name="Producto"
    )
    quantity = models.PositiveIntegerField(verbose_name="Cantidad")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Precio Unitario")
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Subtotal")

    class Meta:
        verbose_name = "Item de Venta"
        verbose_name_plural = "Items de Venta"

    def __str__(self):
        return f"{self.quantity}x {self.product.name}"


class WaitingQueueTicket(models.Model):
    """Model for waiting queue tickets."""
    class TicketStatus(models.TextChoices):
        WAITING = "WAITING", "En Espera"
        CALLING = "CALLING", "Llamando"
        ATTENDING = "ATTENDING", "Atendiendo"
        COMPLETED = "COMPLETED", "Completado"  # Completado en recepcion, esperando al doctor
        DOCTOR_CALLING = "DOCTOR_CALLING", "Doctor Llamando"
        IN_CONSULTATION = "IN_CONSULTATION", "En Consulta"
        DISCHARGED = "DISCHARGED", "Dado de Alta"  # Consulta finalizada
        NO_SHOW = "NO_SHOW", "No se presento"
        CANCELLED = "CANCELLED", "Cancelado"

    ticket_number = models.CharField(max_length=20, verbose_name="Numero de Ticket")
    prefix = models.CharField(max_length=5, default="R", verbose_name="Prefijo")
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="waiting_tickets",
        verbose_name="Paciente"
    )
    patient_name = models.CharField(max_length=200, blank=True, verbose_name="Nombre del Paciente")
    patient_cedula = models.CharField(max_length=50, blank=True, verbose_name="Cedula")
    is_registered = models.BooleanField(default=False, verbose_name="Paciente Registrado")
    caja = models.ForeignKey(
        Caja,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tickets",
        verbose_name="Caja Asignada"
    )
    status = models.CharField(
        max_length=20,
        choices=TicketStatus.choices,
        default=TicketStatus.WAITING,
        verbose_name="Estado"
    )
    arrived_at = models.DateTimeField(auto_now_add=True, verbose_name="Hora de Llegada")
    called_at = models.DateTimeField(null=True, blank=True, verbose_name="Hora de Llamada")
    attended_at = models.DateTimeField(null=True, blank=True, verbose_name="Hora de Atencion")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Hora de Finalizacion")
    attended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attended_tickets",
        verbose_name="Atendido por"
    )
    assigned_room = models.ForeignKey(
        "departments.DepartmentRoom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="waiting_tickets",
        verbose_name="Area de Atencion"
    )
    assigned_doctor = models.ForeignKey(
        "staff.Doctor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tickets",
        verbose_name="Doctor Asignado"
    )
    doctor_ticket_number = models.CharField(max_length=20, blank=True, verbose_name="Ticket de Consultorio")
    notes = models.TextField(blank=True, verbose_name="Notas")
    date = models.DateField(auto_now_add=True, verbose_name="Fecha")
    # Campos para la consulta médica
    doctor_called_at = models.DateTimeField(null=True, blank=True, verbose_name="Doctor Llamó")
    consultation_started_at = models.DateTimeField(null=True, blank=True, verbose_name="Inicio de Consulta")
    consultation_ended_at = models.DateTimeField(null=True, blank=True, verbose_name="Fin de Consulta")

    class Meta:
        verbose_name = "Ticket de Espera"
        verbose_name_plural = "Tickets de Espera"
        ordering = ["arrived_at"]
        indexes = [
            models.Index(fields=["date", "status"]),
            models.Index(fields=["caja", "status"]),
        ]

    def __str__(self):
        return f"{self.prefix}-{self.ticket_number}"

    @classmethod
    def generate_ticket_number(cls, prefix="R"):
        """Generate next ticket number for today."""
        from django.utils import timezone
        today = timezone.now().date()
        last_ticket = cls.objects.filter(
            date=today,
            prefix=prefix
        ).order_by("-ticket_number").first()

        if last_ticket:
            try:
                last_num = int(last_ticket.ticket_number)
                return str(last_num + 1).zfill(3)
            except ValueError:
                pass
        return "001"


class TipoPantalla(models.TextChoices):
    """Tipos de pantalla de turnos."""
    CAJAS = "CAJAS", "Solo Cajas"
    DOCTORES = "DOCTORES", "Solo Doctores/Consultorios"
    TECNICOS = "TECNICOS", "Solo Tecnólogos (Farmacia, Lab, Radiología)"
    MIXTO = "MIXTO", "Cajas y Doctores"
    TODOS = "TODOS", "Todas las Áreas"


class PantallaTurnos(models.Model):
    """Configuración de pantallas para mostrar turnos en salas de espera."""
    nombre = models.CharField(
        max_length=100,
        verbose_name="Nombre de la Pantalla",
        help_text="Ej: Sala de Espera A, Pantalla Consultorios Piso 1"
    )
    departamento = models.ForeignKey(
        "departments.Department",
        on_delete=models.CASCADE,
        related_name="pantallas_turnos",
        verbose_name="Departamento",
        null=True,
        blank=True,
        help_text="Opcional para pantallas de tipo Tecnólogos o Todas las Áreas"
    )
    tipo = models.CharField(
        max_length=20,
        choices=TipoPantalla.choices,
        default=TipoPantalla.DOCTORES,
        verbose_name="Tipo de Pantalla"
    )
    consultorios = models.ManyToManyField(
        "departments.DepartmentRoom",
        blank=True,
        related_name="pantallas_turnos",
        verbose_name="Areas de Atencion",
        help_text="Seleccionar areas a mostrar (consultorios, laboratorio, radiologia, etc.)",
        limit_choices_to={"room_type__in": ["CONSULT_ROOM", "LAB", "IMAGING", "PHARMACY", "TRIAGE", "OBSERVATION"], "is_active": True}
    )
    cajas = models.ManyToManyField(
        Caja,
        blank=True,
        related_name="pantallas_turnos",
        verbose_name="Cajas",
        help_text="Seleccionar cajas a mostrar (solo para tipo Cajas o Mixto)"
    )
    mostrar_estadisticas = models.BooleanField(
        default=True,
        verbose_name="Mostrar Estadísticas",
        help_text="Mostrar contadores de pacientes en espera"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Activa"
    )
    orden = models.PositiveIntegerField(
        default=0,
        verbose_name="Orden",
        help_text="Orden de aparición en el listado"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Pantalla de Turnos"
        verbose_name_plural = "Pantallas de Turnos"
        ordering = ["departamento__name", "orden", "nombre"]

    def __str__(self):
        if self.departamento:
            return f"{self.nombre} - {self.departamento.name}"
        return f"{self.nombre} (General)"

    def get_url(self):
        """Genera la URL para acceder a esta pantalla."""
        from django.urls import reverse
        return reverse("pantalla-config", kwargs={"pantalla_id": self.id})

    def get_consultorios_display(self):
        """Retorna lista de consultorios asignados."""
        return ", ".join([c.name or f"Consultorio {c.room_number}" for c in self.consultorios.all()])

    def get_cajas_display(self):
        """Retorna lista de cajas asignadas."""
        return ", ".join([str(c) for c in self.cajas.all()])


class TechnicianAreaType(models.TextChoices):
    """Types of technician service areas."""
    LAB = "LAB", "Laboratorio"
    IMAGING = "IMAGING", "Radiologia/Imagenes"
    PHARMACY = "PHARMACY", "Farmacia"


class TechnicianAreaAssignment(models.Model):
    """Model for tracking which technician is assigned to which service area/room."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="technician_area_assignments",
        verbose_name="Tecnologo"
    )
    room = models.ForeignKey(
        "departments.DepartmentRoom",
        on_delete=models.CASCADE,
        related_name="technician_assignments",
        verbose_name="Area de Atencion",
        limit_choices_to={"room_type__in": ["LAB", "IMAGING", "PHARMACY"], "is_active": True}
    )
    area_type = models.CharField(
        max_length=20,
        choices=TechnicianAreaType.choices,
        verbose_name="Tipo de Area"
    )
    date = models.DateField(verbose_name="Fecha")
    start_time = models.TimeField(verbose_name="Hora de Inicio")
    end_time = models.TimeField(null=True, blank=True, verbose_name="Hora de Fin")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    patients_attended = models.PositiveIntegerField(default=0, verbose_name="Pacientes Atendidos")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Asignacion de Area de Tecnologo"
        verbose_name_plural = "Asignaciones de Areas de Tecnologos"
        ordering = ["-date", "-start_time"]
        indexes = [
            models.Index(fields=["room", "date", "is_active"]),
            models.Index(fields=["user", "date", "area_type"]),
        ]

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.room.name} ({self.date})"

    @classmethod
    def get_active_assignment(cls, user, area_type):
        """Get active area assignment for a user and area type today."""
        from django.utils import timezone
        today = timezone.now().date()
        return cls.objects.filter(
            user=user,
            area_type=area_type,
            date=today,
            is_active=True
        ).select_related('room').first()
