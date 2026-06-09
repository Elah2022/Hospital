from django.db import migrations, models
import django.db.models.deletion


def create_default_categories(apps, schema_editor):
    InventoryItemCategory = apps.get_model('ui', 'InventoryItemCategory')
    default_categories = [
        {'name': 'Insumos Médicos', 'color': '#1d4ed8'},
        {'name': 'Equipos', 'color': '#d97706'},
        {'name': 'Limpieza', 'color': '#059669'},
        {'name': 'Oficina', 'color': '#7c3aed'},
        {'name': 'Otros', 'color': '#64748b'},
    ]
    for cat in default_categories:
        InventoryItemCategory.objects.get_or_create(name=cat['name'], defaults={'color': cat['color']})


def migrate_categories(apps, schema_editor):
    InventoryItem = apps.get_model('ui', 'InventoryItem')
    InventoryItemCategory = apps.get_model('ui', 'InventoryItemCategory')

    # Map old category codes to new category names
    category_map = {
        'INSUMO': 'Insumos Médicos',
        'EQUIPO': 'Equipos',
        'LIMPIEZA': 'Limpieza',
        'OFICINA': 'Oficina',
        'OTRO': 'Otros',
    }

    for item in InventoryItem.objects.all():
        if item.legacy_category:
            new_cat_name = category_map.get(item.legacy_category, 'Otros')
            try:
                cat = InventoryItemCategory.objects.get(name=new_cat_name)
                item.category = cat
                item.save()
            except InventoryItemCategory.DoesNotExist:
                pass


class Migration(migrations.Migration):

    dependencies = [
        ('ui', '0010_inventoryitem_medicalexam_pharmacyproduct'),
    ]

    operations = [
        # Step 1: Create the new InventoryItemCategory model
        migrations.CreateModel(
            name='InventoryItemCategory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=50, unique=True, verbose_name='Nombre')),
                ('color', models.CharField(default='#2563eb', max_length=7, verbose_name='Color')),
                ('is_active', models.BooleanField(default=True, verbose_name='Activo')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'verbose_name': 'Categoría de Inventario',
                'verbose_name_plural': 'Categorías de Inventario',
                'ordering': ['name'],
            },
        ),
        # Step 2: Create default categories
        migrations.RunPython(create_default_categories, migrations.RunPython.noop),
        # Step 3: Rename old category field to legacy_category
        migrations.RenameField(
            model_name='inventoryitem',
            old_name='category',
            new_name='legacy_category',
        ),
        # Step 4: Add new FK category field
        migrations.AddField(
            model_name='inventoryitem',
            name='category',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='items',
                to='ui.inventoryitemcategory',
                verbose_name='Categoría'
            ),
        ),
        # Step 5: Migrate data from old to new
        migrations.RunPython(migrate_categories, migrations.RunPython.noop),
        # Step 6: Remove the legacy field
        migrations.RemoveField(
            model_name='inventoryitem',
            name='legacy_category',
        ),
    ]
