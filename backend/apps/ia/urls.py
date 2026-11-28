from django.urls import path

from . import views

urlpatterns = [
    path("ia/asistente", views.AsistenteView.as_view(), name="ia-asistente"),
    path("ia/interpretar-envio", views.InterpretarEnvioView.as_view(), name="ia-interpretar-envio"),
    path("ia/interpretar", views.InterpretarView.as_view(), name="ia-interpretar"),
    path("ia/analizar-estafa", views.AnalizarEstafaView.as_view(), name="ia-analizar-estafa"),
]
