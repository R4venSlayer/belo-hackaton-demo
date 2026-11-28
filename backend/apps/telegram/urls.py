from django.urls import path

from . import views

urlpatterns = [
    path("telegram/estado", views.EstadoView.as_view(), name="telegram-estado"),
    path("telegram/vincular", views.VincularView.as_view(), name="telegram-vincular"),  # app
    path("telegram/confirmar", views.ConfirmarView.as_view(), name="telegram-confirmar"),  # bot, contrato §5.1
    path("telegram/desvincular", views.DesvincularView.as_view(), name="telegram-desvincular"),  # bot o app
]
