"""Composición de la vista operativa de la delegación."""
from actividades.selectores_mesa import pendientes_delegado


def contexto_mesa(usuario):
    revisiones, alertas, cantidad = pendientes_delegado(usuario)
    return {'revisiones': revisiones, 'alertas': alertas, 'cantidad': cantidad}
