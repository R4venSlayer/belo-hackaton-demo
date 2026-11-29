from django.urls import path

from . import views

urlpatterns = [
    path("credito/perfil", views.PerfilView.as_view(), name="credito-perfil"),
    path("credito/simular", views.SimularView.as_view(), name="credito-simular"),
    path("credito/ofertas", views.OfertasView.as_view(), name="credito-ofertas"),
    path("credito/ofertas/<uuid:pk>/aceptar", views.AceptarView.as_view(), name="credito-aceptar"),
    path("creditos", views.CreditosView.as_view(), name="creditos"),
    path("creditos/<uuid:pk>", views.CreditoView.as_view(), name="credito"),
    path("creditos/<uuid:pk>/pagar", views.PagarView.as_view(), name="credito-pagar"),
    path("creditos/<uuid:pk>/arrepentimiento", views.ArrepentimientoView.as_view(), name="credito-arrepentimiento"),
]
