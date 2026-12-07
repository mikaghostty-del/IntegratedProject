"""Acceso básico, inicio autenticado y administración autorizada de usuarios."""

from django.contrib.auth.views import PasswordResetCompleteView, PasswordResetDoneView
from django.urls import path

from .recuperacion import ConfirmarRecuperacion, SolicitarRecuperacion

from . import views, gestion, vistas_ausencias

app_name = 'cuentas'
urlpatterns = [
    path('login/', views.VistaDeAcceso.as_view(), name='login'),
    path('cuentas/recuperar/', SolicitarRecuperacion.as_view(), name='recuperar_contrasena'),
    path('cuentas/recuperar/enviado/', PasswordResetDoneView.as_view(template_name='cuentas/recuperacion_enviada.html'), name='recuperacion_enviada'),
    path('cuentas/recuperar/<uidb64>/<token>/', ConfirmarRecuperacion.as_view(), name='recuperacion_confirmar'),
    path('cuentas/recuperacion-completa/', PasswordResetCompleteView.as_view(template_name='cuentas/recuperacion_completa.html'), name='recuperacion_completa'),
    path('cuentas/inicio/', views.inicio, name='inicio'),
    path('cuentas/mi-cuenta/', views.mi_cuenta, name='mi_cuenta'),
    path('cuentas/mi-cuenta/contrasena/', views.cambiar_contrasena, name='cambiar_contrasena'),
    path('cuentas/salir/', views.VistaDeSalida.as_view(), name='salir'),
    path('cuentas/cambiar-contrasena-temporal/', views.cambiar_contrasena_temporal, name='cambiar_contrasena_temporal'),
    path('cuentas/usuarios/', views.usuarios_list, name='usuarios_list'),
    path('cuentas/usuarios/nuevo/', views.usuario_crear, name='usuario_crear'),
    path('cuentas/usuarios/<int:pk>/editar/', views.usuario_editar, name='usuario_editar'),
    path('cuentas/usuarios/<int:pk>/eliminar/', views.usuario_eliminar, name='usuario_eliminar'),
    path('cuentas/ausencias/', vistas_ausencias.ausencias_list, name='ausencias_list'),
    path('cuentas/ausencias/nueva/', vistas_ausencias.ausencia_crear, name='ausencia_crear'),
    path('cuentas/ausencias/<int:pk>/editar/', vistas_ausencias.ausencia_editar, name='ausencia_editar'),
    path('cuentas/ausencias/<int:pk>/eliminar/', vistas_ausencias.ausencia_eliminar, name='ausencia_eliminar'),
]

# El ámbito se fija aquí, nunca se toma del POST ni del query string.
for ambito in ("delegados", "funcionarios"):
    urlpatterns += [
        path(f'cuentas/{ambito}/', gestion.listado, {"ambito": ambito}, name=f'{ambito}_list'),
        path(f'cuentas/{ambito}/nuevo/', gestion.formulario, {"ambito": ambito}, name=f'{ambito}_crear'),
        path(f'cuentas/{ambito}/<int:pk>/editar/', gestion.formulario, {"ambito": ambito}, name=f'{ambito}_editar'),
        path(f'cuentas/{ambito}/<int:pk>/activar/', gestion.estado, {"ambito": ambito, "activo": True}, name=f'{ambito}_activar'),
        path(f'cuentas/{ambito}/<int:pk>/desactivar/', gestion.estado, {"ambito": ambito, "activo": False}, name=f'{ambito}_desactivar'),
    ]
