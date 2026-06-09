from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("patients", "0002_patient_eps_document_patient_eps_member_id_and_more"),
        ("departments", "0001_initial"),
        ("appointments", "0001_initial"),
        ("episodes", "0001_initial"),
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Invoice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("invoice_number", models.CharField(blank=True, max_length=30, unique=True)),
                ("amount", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("copay", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("insurance_authorized", models.BooleanField(default=False)),
                ("insurance_provider", models.CharField(blank=True, max_length=120)),
                ("notes", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("DRAFT", "Borrador"), ("ISSUED", "Emitida"), ("PAID", "Pagada"), ("CANCELLED", "Anulada")], default="DRAFT", max_length=20)),
                ("issued_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("appointment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="invoices", to="appointments.appointment")),
                ("department", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="invoices", to="departments.department")),
                ("episode", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="invoices", to="episodes.careepisode")),
                ("issued_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="issued_invoices", to="users.user")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="invoices", to="patients.patient")),
            ],
            options={
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddIndex(
            model_name="invoice",
            index=models.Index(fields=["status", "created_at"], name="billing_inv_status_created_idx"),
        ),
        migrations.AddIndex(
            model_name="invoice",
            index=models.Index(fields=["patient", "created_at"], name="billing_inv_patient_created_idx"),
        ),
    ]
