from django.contrib import admin

from .models import TokenMovil


@admin.register(TokenMovil)
class TokenMovilAdmin(admin.ModelAdmin):
    """Permite revisar y revocar (eliminar) sesiones de la app móvil."""

    list_display = ('usuario', 'creado_en', 'expira_en', 'ultimo_uso')
    readonly_fields = ('usuario', 'creado_en', 'expira_en', 'ultimo_uso')
    exclude = ('clave_hash', 'version_sesion')
    search_fields = ('usuario__email',)

    def has_add_permission(self, request):
        return False
