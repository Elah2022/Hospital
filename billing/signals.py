"""
Billing signals for automatic charge creation.

Charges are created automatically when:
- Appointment marked ATTENDED → consultation charge
- Hospital LAB/IMAGING order created → exam charge on hospitalization invoice
- PharmacySale created → medication charges (con o sin fórmula)
- RoomAllotment DISCHARGED → room day charges
"""
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver

from appointments.models import Appointment, AppointmentStatus
from ui.models import ServiceCharge, ServiceCategory


# ─── helpers ──────────────────────────────────────────────────────────────────

def _get_hosp_invoice(patient):
    """Return the active hospitalization invoice for a patient, or None."""
    from rooms.models import RoomAllotment, AllotmentStatus
    from billing.models import Invoice, InvoiceStatus
    allotment = RoomAllotment.objects.filter(
        patient=patient, status=AllotmentStatus.ACTIVE
    ).select_related('invoice').first()
    if allotment and allotment.invoice and allotment.invoice.status == InvoiceStatus.DRAFT:
        return allotment.invoice, allotment
    return None, allotment


def _find_service(name_hint, category=None):
    """Try to find a ServiceCharge by partial name match, optionally within a category."""
    qs = ServiceCharge.objects.filter(is_active=True)
    if category:
        qs = qs.filter(category=category)
    # Try exact word match first
    for word in name_hint.split():
        if len(word) > 4:
            match = qs.filter(name__icontains=word).first()
            if match:
                return match
    return qs.first()


# ─── 1. Appointment attended → consultation charge ────────────────────────────

@receiver(pre_save, sender=Appointment)
def capture_appointment_status(sender, instance, **kwargs):
    if instance.pk:
        try:
            instance._previous_status = Appointment.objects.get(pk=instance.pk).status
        except Appointment.DoesNotExist:
            instance._previous_status = None
    else:
        instance._previous_status = None


@receiver(post_save, sender=Appointment)
def auto_charge_on_appointment_attended(sender, instance, created, **kwargs):
    previous_status = getattr(instance, '_previous_status', None)
    if instance.status != AppointmentStatus.ATTENDED or previous_status == AppointmentStatus.ATTENDED:
        return

    from billing.models import Charge
    consultation_service = ServiceCharge.objects.filter(
        category=ServiceCategory.CONSULTA, is_active=True
    ).first()
    if not consultation_service:
        return

    # Evitar doble cobro: ya sea por esta cita o cobrado hoy en recepción
    already_charged = Charge.objects.filter(
        patient=instance.patient,
        service=consultation_service,
        created_at__date=instance.appointment_date
    ).exists()
    if already_charged:
        return

    Charge.create_charge(
        patient=instance.patient,
        service=consultation_service,
        quantity=1,
        appointment=instance,
        description=f"Consulta medica - Dr. {instance.doctor.full_name}",
        notes=f"Cita #{instance.id} - {instance.reason}" if instance.reason else f"Cita #{instance.id}"
    )


# ─── 2. Hospital order (LAB / IMAGING) created → exam charge ─────────────────

@receiver(post_save, sender='patients.HospitalOrder')
def auto_charge_on_hospital_order(sender, instance, created, **kwargs):
    """When a doctor creates a LAB or IMAGING hospital order for a hospitalized
    patient, add the charge to the patient's active hospitalization invoice."""
    if not created:
        return

    from patients.models import HospitalOrderType
    if instance.order_type not in (HospitalOrderType.LAB, HospitalOrderType.IMAGING):
        return

    from billing.models import Charge, Invoice, InvoiceStatus, ChargeType
    from departments.models import Department

    invoice, allotment = _get_hosp_invoice(instance.patient)
    if not invoice:
        # Patient not hospitalized or no draft invoice — skip auto-charge
        return

    # One charge per exam listed in exam_type (comma-separated)
    exam_names = [e.strip() for e in (instance.exam_type or instance.title or '').split(',') if e.strip()]
    if not exam_names:
        exam_names = [instance.title or str(instance.order_type)]

    category_hint = 'PROCEDIMIENTO'
    for exam_name in exam_names:
        service = _find_service(exam_name, category=category_hint)
        if service:
            already = Charge.objects.filter(
                invoice=invoice,
                service=service,
                description__icontains=exam_name[:30]
            ).exists()
            if already:
                continue
            Charge.objects.create(
                invoice=invoice,
                patient=instance.patient,
                charge_type=ChargeType.SERVICE,
                service=service,
                quantity=1,
                unit_price=service.base_amount,
                subtotal=service.base_amount,
                description=exam_name,
                notes=f"Orden #{instance.order_number}"
            )
        else:
            # No matching service — create charge with price 0 so reception can fill it
            Charge.objects.create(
                invoice=invoice,
                patient=instance.patient,
                charge_type=ChargeType.SERVICE,
                service=None,
                quantity=1,
                unit_price=0,
                subtotal=0,
                description=exam_name,
                notes=f"Orden #{instance.order_number} — precio pendiente de asignar"
            )
    invoice.recalculate_total()


# ─── 3. PharmacySale created → medication charges ────────────────────────────
# El signal anterior escuchaba PharmacyTicket pero nunca disparaba porque:
# - Ventas sin fórmula no crean ticket
# - Ventas con fórmula crean el ticket ya con status DISPENSED (sin transición)
# Ahora escuchamos PharmacySale y usamos on_commit para que los ítems ya existan.

def _do_pharmacy_billing(sale_pk):
    """Crea cobros en factura a partir de los ítems de una venta de farmacia."""
    try:
        from ui.models import PharmacySale
        from billing.models import Charge, ChargeType
        sale = PharmacySale.objects.prefetch_related('items__product').get(pk=sale_pk)
    except Exception:
        return

    if not sale.patient_id:
        return  # Venta sin paciente — no se puede facturar

    patient = sale.patient
    invoice, _ = _get_hosp_invoice(patient)
    if not invoice:
        invoice = Charge._get_or_create_draft_invoice(patient)

    for item in sale.items.select_related('product').all():
        product = item.product
        Charge.objects.create(
            invoice=invoice,
            patient=patient,
            charge_type=ChargeType.PHARMACY,
            pharmacy_product=product,
            service=None,
            quantity=item.quantity,
            unit_price=item.unit_price,
            subtotal=item.subtotal,
            description=product.name if product else 'Medicamento',
            notes=f"Venta #{sale.sale_number}"
        )
    invoice.recalculate_total()


# La facturación de ventas de farmacia se maneja directamente en ui/views.py::api_pharmacy_sale
# para garantizar que los PharmacySaleItem ya existan al momento de crear los cobros.


# ─── 4. RoomAllotment DISCHARGED → room day charges ──────────────────────────

@receiver(pre_save, sender='rooms.RoomAllotment')
def capture_allotment_status(sender, instance, **kwargs):
    if instance.pk:
        try:
            from rooms.models import RoomAllotment
            instance._previous_status = RoomAllotment.objects.get(pk=instance.pk).status
        except Exception:
            instance._previous_status = None
    else:
        instance._previous_status = None


@receiver(post_save, sender='rooms.RoomAllotment')
def auto_charge_on_discharge(sender, instance, created, **kwargs):
    """On patient discharge, add room day charges to the hospitalization invoice."""
    from rooms.models import AllotmentStatus
    previous = getattr(instance, '_previous_status', None)
    if instance.status != AllotmentStatus.DISCHARGED or previous == AllotmentStatus.DISCHARGED:
        return

    from billing.models import Invoice, InvoiceStatus, Charge, ChargeType

    # Find the invoice linked to this allotment, or find draft invoice for patient
    invoice = instance.invoice
    if not invoice:
        invoice = Invoice.objects.filter(
            patient=instance.patient, status=InvoiceStatus.DRAFT
        ).first()
    if not invoice or invoice.status != InvoiceStatus.DRAFT:
        return

    days = instance.days_stayed

    # Find room day service
    room_service = ServiceCharge.objects.filter(
        code='HOSP-001', is_active=True
    ).first() or ServiceCharge.objects.filter(
        category='HOSPITALIZACION', is_active=True
    ).first()

    if room_service:
        price = float(instance.daily_rate) if instance.daily_rate else float(room_service.base_amount)
        Charge.objects.create(
            invoice=invoice,
            patient=instance.patient,
            charge_type=ChargeType.SERVICE,
            service=room_service,
            quantity=days,
            unit_price=price,
            subtotal=price * days,
            description=f"Hospitalizacion {days} dia(s) — Hab. {instance.room.room_number}",
            notes=f"Ingreso: {instance.allotment_date.strftime('%d/%m/%Y')} — Alta: {instance.actual_discharge.strftime('%d/%m/%Y') if instance.actual_discharge else 'hoy'}"
        )
        invoice.recalculate_total()
