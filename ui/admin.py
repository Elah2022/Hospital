from django.contrib import admin
from django.utils.html import format_html
from ui.models import Caja, CajaAssignment, PantallaTurnos


@admin.register(Caja)
class CajaAdmin(admin.ModelAdmin):
    list_display = ['number', 'name', 'department', 'is_active', 'location']
    list_filter = ['is_active', 'department']
    search_fields = ['name', 'location']
    ordering = ['number']


@admin.register(CajaAssignment)
class CajaAssignmentAdmin(admin.ModelAdmin):
    list_display = ['caja', 'user', 'date', 'start_time', 'is_active']
    list_filter = ['is_active', 'date', 'caja']
    search_fields = ['user__username', 'caja__name']
    ordering = ['-date', '-start_time']


@admin.register(PantallaTurnos)
class PantallaTurnosAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'departamento', 'tipo', 'get_consultorios', 'get_cajas', 'is_active', 'url_link', 'orden']
    list_filter = ['departamento', 'tipo', 'is_active']
    search_fields = ['nombre', 'departamento__name']
    ordering = ['departamento__name', 'orden', 'nombre']
    filter_horizontal = ['consultorios', 'cajas']
    fieldsets = (
        ('Información General', {
            'fields': ('nombre', 'departamento', 'tipo', 'is_active', 'orden')
        }),
        ('Consultorios (para tipo Doctores o Mixto)', {
            'fields': ('consultorios',),
            'classes': ('collapse',),
            'description': 'Seleccione los consultorios que se mostrarán en esta pantalla.'
        }),
        ('Cajas (para tipo Cajas o Mixto)', {
            'fields': ('cajas',),
            'classes': ('collapse',),
            'description': 'Seleccione las cajas que se mostrarán en esta pantalla.'
        }),
        ('Opciones', {
            'fields': ('mostrar_estadisticas',),
        }),
    )

    def get_consultorios(self, obj):
        consultorios = obj.get_consultorios_display()
        return consultorios if consultorios else "-"
    get_consultorios.short_description = "Consultorios"

    def get_cajas(self, obj):
        cajas = obj.get_cajas_display()
        return cajas if cajas else "-"
    get_cajas.short_description = "Cajas"

    def url_link(self, obj):
        url = obj.get_url()
        return format_html(
            '<a href="{}" target="_blank" title="Abrir pantalla">🖥️ Ver Pantalla</a>',
            url
        )
    url_link.short_description = "Enlace"
