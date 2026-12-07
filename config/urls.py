"""Rutas del esqueleto público y del administrador de Django."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', TemplateView.as_view(template_name='landing.html'), name='landing'),
    path('actividades/', include('actividades.urls')),
    path('agenda/', include('agenda.urls')),
    path('', include('cuentas.urls')),
    path('organizacion/', include('organizacion.urls')),
    path('indicadores/', include('indicadores.urls')),
    path('beneficios/', include('beneficios.urls')),
    path('api/movil/v1/', include('api_movil.urls')),
]
