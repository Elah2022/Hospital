from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("patients", "0002_patient_eps_document_patient_eps_member_id_and_more"),
        ("departments", "0001_initial"),
        ("reception", "0004_queue_ticket_document_input"),
        ("appointments", "0001_initial"),
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="CareEpisode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("episode_type", models.CharField(choices=[("EMERGENCY", "Episodio de urgencias"), ("OUTPATIENT", "Episodio ambulatorio"), ("HOSPITALIZATION", "Episodio hospitalario"), ("TRANSFER", "Traslado interno"), ("READMISSION", "Reingreso")], max_length=30)),
                ("status", models.CharField(choices=[("WAITING", "En espera"), ("IN_PROGRESS", "En consulta"), ("COMPLETED", "Finalizado"), ("CANCELLED", "Cancelado")], default="WAITING", max_length=20)),
                ("reason", models.TextField(blank=True)),
                ("started_at", models.DateTimeField()),
                ("ended_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("appointment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="episodes", to="appointments.appointment")),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_episodes", to="users.user")),
                ("department", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="episodes", to="departments.department")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="episodes", to="patients.patient")),
                ("previous_episode", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="readmissions", to="episodes.careepisode")),
                ("source_ticket", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="episodes", to="reception.queueticket")),
                ("transfer_to_department", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="incoming_transfers", to="departments.department")),
            ],
            options={
                "ordering": ("-started_at",),
            },
        ),
        migrations.AddIndex(
            model_name="careepisode",
            index=models.Index(fields=["patient", "started_at"], name="episodes_episode_patient_started_idx"),
        ),
        migrations.AddIndex(
            model_name="careepisode",
            index=models.Index(fields=["department", "status"], name="episodes_episode_department_status_idx"),
        ),
        migrations.AddIndex(
            model_name="careepisode",
            index=models.Index(fields=["episode_type", "status"], name="episodes_episode_type_status_idx"),
        ),
    ]
