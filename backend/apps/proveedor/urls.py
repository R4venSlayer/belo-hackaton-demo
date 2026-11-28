from django.urls import path

from . import views

urlpatterns = [
    path("paises", views.PaisesView.as_view(), name="paises"),
    path("mercado", views.MercadoView.as_view(), name="mercado"),
]
