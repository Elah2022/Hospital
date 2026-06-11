from django.db import migrations


def fix_superuser_role(apps, schema_editor):
    """Los superusuarios que quedaron con el rol por defecto (RECEPTION)
    pasan a tener el rol SUPERUSER."""
    User = apps.get_model("users", "User")
    User.objects.filter(is_superuser=True, role="RECEPTION").update(role="SUPERUSER")


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0013_alter_systemrole_base_role"),
    ]

    operations = [
        migrations.RunPython(fix_superuser_role, noop),
    ]
