"""Contexto común del shell visual; sin permisos ni escrituras implícitas."""
from django.shortcuts import render

from indicadores.models import Periodo


def render_agenda(request, plantilla, periodo, contexto):
    return render(request, plantilla, {
        **contexto, 'periodo': periodo,
        'periodos': Periodo.objects.order_by('-fecha_inicio', '-pk'),
    })
