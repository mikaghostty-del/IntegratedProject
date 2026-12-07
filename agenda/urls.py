from django.urls import path

from . import views

app_name = 'agenda'
urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('perfil/', views.perfil, name='perfil'),
    path('delegado/', views.dashboard, name='dashboard'),
    path('delegado/funcionario/<int:pk>/', views.funcionario_detalle, name='funcionario_detalle'),
    path('delegaciones/', views.delegaciones, name='delegaciones'),
    path('delegaciones/<int:pk>/', views.delegacion_detalle, name='delegacion_detalle'),
    path('administrador/', views.panel_admin, name='panel_admin'),
    path('tubo/', views.tubo, name='tubo'),
    path('tubo/compromiso/<int:pk>/retirar/', views.retirar_compromiso, name='retirar_compromiso'),
]
