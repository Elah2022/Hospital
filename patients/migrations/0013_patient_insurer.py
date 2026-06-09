from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('patients', '0012_hospital_orders'),
        ('billing', '0007_invoice_payment_method'),
    ]

    operations = [
        migrations.AddField(
            model_name='patient',
            name='insurer',
            field=models.ForeignKey(
                to='billing.Insurer',
                on_delete=django.db.models.deletion.SET_NULL,
                null=True, blank=True,
                related_name='patients',
                verbose_name='Aseguradora',
            ),
        ),
    ]
