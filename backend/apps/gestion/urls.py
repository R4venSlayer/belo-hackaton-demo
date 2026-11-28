from django.urls import path

from . import views

urlpatterns = [
    path("me/resumen", views.ResumenView.as_view(), name="resumen"),
    path("me/movimientos", views.MovimientosView.as_view(), name="movimientos"),
    path("me/depositos", views.DepositoView.as_view(), name="depositos"),
]
