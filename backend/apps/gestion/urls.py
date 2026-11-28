from django.urls import path

from . import views

urlpatterns = [
    # Contratos de bot/PLAN.md §5.2 (también los usa la app)
    path("me/resumen", views.ResumenView.as_view(), name="resumen"),
    path("me/saldo", views.SaldoView.as_view(), name="saldo"),
    path("me/movimientos", views.MovimientosView.as_view(), name="movimientos"),
    path("me/rendimiento", views.RendimientoView.as_view(), name="rendimiento"),
    path("me/por-destinatario", views.PorDestinatarioView.as_view(), name="por-destinatario"),
    # App
    path("me/gasto-por-categoria", views.GastoPorCategoriaView.as_view(), name="gasto-por-categoria"),
    path("me/cobros-duplicados", views.CobrosDuplicadosView.as_view(), name="cobros-duplicados"),
    path("me/recargas", views.RecargaView.as_view(), name="recargas"),
]
