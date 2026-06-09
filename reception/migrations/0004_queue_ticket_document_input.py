from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("reception", "0003_queue_ticket_patient_nullable"),
    ]

    operations = [
        migrations.AddField(
            model_name="queueticket",
            name="document_input",
            field=models.CharField(blank=True, max_length=30),
        ),
    ]
