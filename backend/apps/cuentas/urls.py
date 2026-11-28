from django.urls import path

from . import views

urlpatterns = [
    path("auth/csrf", views.CsrfView.as_view(), name="csrf"),
    path("auth/registro", views.RegistroView.as_view(), name="registro"),
    path("auth/ingresar", views.IngresoView.as_view(), name="ingresar"),
    path("auth/salir", views.SalidaView.as_view(), name="salir"),
    path("me", views.MeView.as_view(), name="me"),
    path("destinatarios", views.DestinatariosView.as_view(), name="destinatarios"),
    path("destinatarios/<int:pk>", views.DestinatarioView.as_view(), name="destinatario"),
]
