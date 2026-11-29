from django.urls import path

from . import views

urlpatterns = [
    path("me/saldo", views.SaldoView.as_view(), name="saldo"),
    path("me/resumen", views.ResumenView.as_view(), name="resumen"),
    path("me/movimientos", views.MovimientosView.as_view(), name="movimientos"),
    path("me/gasto-por-categoria", views.GastoPorCategoriaView.as_view(), name="gasto-por-categoria"),
    path("me/por-destinatario", views.PorDestinatarioView.as_view(), name="por-destinatario"),
    path("me/rendimiento", views.RendimientoView.as_view(), name="rendimiento"),
    path("me/alertas", views.AlertasView.as_view(), name="alertas"),
    path("me/dispositivos", views.DispositivosView.as_view(), name="dispositivos"),
    path("me/dispositivos/<uuid:pk>/revocar", views.RevocarDispositivoView.as_view(), name="revocar-dispositivo"),
]
