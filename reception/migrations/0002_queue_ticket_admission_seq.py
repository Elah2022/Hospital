from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("reception", "0001_initial"),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name="queueticket",
            unique_together={("department", "ticket_date", "admission_type", "sequence_number")},
        ),
    ]
