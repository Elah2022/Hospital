from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('billing', '0006_add_charge_types'),
    ]

    operations = [
        migrations.AddField(
            model_name='invoice',
            name='payment_method',
            field=models.CharField(
                max_length=20,
                blank=True,
                verbose_name='Método de pago',
                choices=[
                    ('CASH', 'Efectivo'),
                    ('CARD', 'Tarjeta'),
                    ('TRANSFER', 'Transferencia'),
                    ('INSURANCE', 'Seguro'),
                ],
            ),
        ),
        migrations.AddField(
            model_name='invoice',
            name='paid_at',
            field=models.DateTimeField(null=True, blank=True, verbose_name='Fecha de pago'),
        ),
    ]
