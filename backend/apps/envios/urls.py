from django.urls import path

from . import views

urlpatterns = [
    path("envios", views.EnviosView.as_view(), name="envios"),
    path("envios/interpretar", views.InterpretarView.as_view(), name="envios-interpretar"),
    path("envios/evaluar", views.EvaluarView.as_view(), name="envios-evaluar"),
    path("envios/<uuid:pk>", views.EnvioView.as_view(), name="envio"),
    path("envios/<uuid:pk>/confirmar", views.ConfirmarView.as_view(), name="envio-confirmar"),
    path("envios/<uuid:pk>/esperar", views.EsperarView.as_view(), name="envio-esperar"),
    path("envios/<uuid:pk>/cancelar", views.CancelarView.as_view(), name="envio-cancelar"),
]
