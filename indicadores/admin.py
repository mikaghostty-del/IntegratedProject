from django.contrib import admin
from organizacion.validadores import opciones_asignables
from .models import Periodo, Item, MetaItem


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)
        # Una clase por solicitud evita compartir opciones entre ediciones.
        class FormularioItem(base):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                for nombre, activo in (("cargo", "activo"), ("delegacion", "activa")):
                    campo = self.fields.get(nombre)
                    if campo is not None:
                        campo.queryset = opciones_asignables(
                            campo.queryset, activo, getattr(obj, nombre + "_id", None),
                        )
        return FormularioItem


admin.site.register(Periodo)
admin.site.register(MetaItem)
