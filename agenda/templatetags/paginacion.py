"""Paginador común: `{% paginador pagina param="pagina" etiqueta="actividades" %}`.

Conserva los demás parámetros de la URL (filtros, búsqueda) y muestra los números de página
con puntos suspensivos cuando hay muchas, para no recorrer 450 filas bajando.
"""
from django import template

register = template.Library()


@register.inclusion_tag("includes/_paginador.html", takes_context=True)
def paginador(context, pagina, param="pagina", etiqueta="registros"):
    request = context.get("request")
    consulta = ""
    if request is not None:
        parametros = request.GET.copy()
        parametros.pop(param, None)
        consulta = parametros.urlencode()
    rango = [
        {"n": n, "puntos": False} if isinstance(n, int) else {"n": None, "puntos": True}
        for n in pagina.paginator.get_elided_page_range(pagina.number, on_each_side=2, on_ends=1)
    ]
    return {"pagina": pagina, "param": param, "etiqueta": etiqueta, "consulta": consulta, "rango": rango}
