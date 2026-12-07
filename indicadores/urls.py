from django.urls import path
from . import views

app_name = 'indicadores'
urlpatterns = [
    path('pautas/', views.pautas, name='pautas'),
    path('periodos/', views.periodos, name='periodos'),
    path('metas/', views.metas, name='metas'),
    path('items/', views.ItemListView.as_view(), name='items'),
    path('items/nuevo/', views.ItemCreateView.as_view(), name='item_nuevo'),
    path('items/<int:pk>/editar/', views.ItemUpdateView.as_view(), name='item_editar'),
    path('items/<int:pk>/desactivar/', views.ItemEstadoView.as_view(activar=False), name='item_desactivar'),
    path('items/<int:pk>/activar/', views.ItemEstadoView.as_view(activar=True), name='item_activar'),
]
