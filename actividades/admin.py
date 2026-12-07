from django.contrib import admin

# Register your models here.

from .historial import CambioActividad


@admin.register(CambioActividad)
class CambioActividadAdmin(admin.ModelAdmin):
    """Registro de solo lectura: los cambios no se agregan, editan ni borran a mano."""

    list_display = ("registrado_en", "actividad", "accion", "usuario")
    list_filter = ("accion",)
    search_fields = ("actividad__codigo",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
