from django.urls import path

from . import views

urlpatterns = [
    path("auth/token", views.TokenView.as_view(), name="auth-token"),
    path("auth/token/renovar", views.RenovarView.as_view(), name="auth-renovar"),
    path("auth/salir", views.SalirView.as_view(), name="auth-salir"),
    path("me", views.MeView.as_view(), name="me"),
    path("me/preferencias", views.PreferenciasView.as_view(), name="preferencias"),
    path("destinatarios", views.DestinatariosView.as_view(), name="destinatarios"),
    path("catalogos", views.catalogos, name="catalogos"),
]
