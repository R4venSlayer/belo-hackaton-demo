from django.urls import path

from . import views

urlpatterns = [
    path("envios", views.EnviosView.as_view(), name="envios"),
    path("envios/evaluar", views.EvaluarView.as_view(), name="envios-evaluar"),
    path("envios/<int:pk>", views.EnvioView.as_view(), name="envio"),
    path("envios/<int:pk>/ejecutar", views.EjecutarView.as_view(), name="envio-ejecutar"),
    path("envios/<int:pk>/cancelar", views.CancelarView.as_view(), name="envio-cancelar"),
]
