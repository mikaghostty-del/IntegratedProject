from django.contrib import admin
from .models import Ausencia, Usuario


@admin.register(Ausencia)
class AusenciaAdmin(admin.ModelAdmin):
    list_display = ('funcionario', 'motivo', 'fecha_inicio', 'dias', 'fecha_fin', 'registrado_por', 'creado_en')
    list_filter = ('motivo', 'fecha_inicio', 'funcionario__delegacion')
    search_fields = ('funcionario__first_name', 'funcionario__last_name', 'funcionario__email', 'observaciones')
    date_hierarchy = 'fecha_inicio'

