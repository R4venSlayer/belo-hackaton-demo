from django.urls import path

from . import views

urlpatterns = [
    path("envios", views.EnviosPausadosView.as_view(), name="envios-pausados"),
    path("envios/cotizar", views.CotizarView.as_view(), name="envios-cotizar"),
    path("envios/evaluar", views.EvaluarView.as_view(), name="envios-evaluar"),
    path("envios/<uuid:pk>", views.EnvioView.as_view(), name="envio"),
    path("envios/<uuid:pk>/proposito", views.PropositoView.as_view(), name="envio-proposito"),
    path("envios/<uuid:pk>/confirmar", views.ConfirmarView.as_view(), name="envio-confirmar"),
    path("envios/<uuid:pk>/esperar", views.EsperarView.as_view(), name="envio-esperar"),
    path("envios/<uuid:pk>/parcial", views.ParcialView.as_view(), name="envio-parcial"),
    path("envios/<uuid:pk>/cancelar", views.CancelarView.as_view(), name="envio-cancelar"),
    path("conversiones/cotizar", views.ConversionCotizarView.as_view(), name="conversiones-cotizar"),
    path("conversiones", views.ConversionView.as_view(), name="conversiones"),
]
