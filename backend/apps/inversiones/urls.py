from django.urls import path

from . import views

urlpatterns = [
    path("fondos", views.FondosView.as_view(), name="fondos"),
    path("fondos/<str:codigo>/serie", views.SerieView.as_view(), name="fondo-serie"),
    path("inversiones/simular", views.SimularView.as_view(), name="inversiones-simular"),
    path("inversiones/ordenes", views.OrdenesView.as_view(), name="inversiones-ordenes"),
    path("me/inversiones", views.MisInversionesView.as_view(), name="mis-inversiones"),
]
