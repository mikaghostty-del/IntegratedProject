from django.urls import path

from . import views, vistas_historial, vistas_solicitudes

app_name = 'actividades'
urlpatterns = [
    path('solicitudes/<int:pk>/foto/', vistas_solicitudes.foto, name='solicitud_foto'),
    path('solicitudes/<int:pk>/revisar/', vistas_solicitudes.revisar, name='solicitud_revisar'),
    path('solicitudes/nueva/', vistas_solicitudes.nueva, name='solicitud_nueva'),
    path('solicitudes/<int:pk>/', vistas_solicitudes.detalle, name='solicitud_detalle'),
    path('solicitudes/<int:pk>/estado/', vistas_solicitudes.estado, name='solicitud_estado'),
    path('solicitudes/<int:pk>/reprogramar/', vistas_solicitudes.reprogramar, name='solicitud_reprogramar'),
    path('solicitudes/<int:pk>/reasignar/', vistas_solicitudes.reasignar, name='solicitud_reasignar'),
    path('asignar/', views.asignar, name='asignar'),
    path('<int:pk>/entregar/', views.entregar, name='entregar'),
    path('mis/', views.mis_actividades, name='mis_actividades'),
    path('nueva/', views.registrar, name='registrar'),
    path('realizada/nueva/', views.actividad_realizada, name='actividad_realizada'),
    path('compromisos/nuevo/', vistas_solicitudes.compromiso_nuevo, name='compromiso_nuevo'),
    path('<int:pk>/retirar-tubo/', views.retirar_tubo, name='retirar_tubo'),
    path('evidencia/<int:pk>/corregir/', views.corregir, name='corregir'),
    path('evidencia/<int:pk>/archivo/', views.archivo_evidencia, name='archivo_evidencia'),
    path('<int:pk>/evidencia-complementaria/', views.evidencia_complementaria,
         name='evidencia_complementaria'),
    path('evidencia-complementaria/<int:pk>/archivo/',
         views.archivo_evidencia_complementaria,
         name='archivo_evidencia_complementaria'),
    path('validacion/', views.cola_validacion, name='cola_validacion'),
    path('<int:pk>/puntaje/', views.revisar_puntaje, name='revisar_puntaje'),
    path('<int:pk>/solicitar-correccion/', views.solicitar_correccion, name='solicitar_correccion'),
    path('correccion/<int:pk>/foto/', views.foto_correccion, name='foto_correccion'),
    path('correccion/version/<int:pk>/foto/', views.foto_version_correccion, name='foto_version_correccion'),
    path('<int:pk>/correccion/', views.reenviar_correccion, name='reenviar_correccion'),
    path('validacion/<int:pk>/', views.validar, name='validar'),
    path('historial/', views.historial_validaciones, name='historial_validaciones'),
    path('cambios/', vistas_historial.cambios, name='cambios'),
    path('<int:pk>/historial/', vistas_historial.historial_actividad, name='historial_actividad'),
]