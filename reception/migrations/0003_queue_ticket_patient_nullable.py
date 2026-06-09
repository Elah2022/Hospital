from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("reception", "0002_queue_ticket_admission_seq"),
    ]

    operations = [
        migrations.AlterField(
            model_name="queueticket",
            name="patient",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.PROTECT,
                related_name="queue_tickets",
                to="patients.patient",
            ),
        ),
    ]
