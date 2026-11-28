from django.urls import path

from . import views

urlpatterns = [
    path("telegram/vincular", views.VincularView.as_view(), name="telegram-vincular"),
    path("telegram/bot/vincular", views.BotVincularView.as_view(), name="bot-vincular"),
    path("telegram/bot/resumen", views.BotResumenView.as_view(), name="bot-resumen"),
    path("telegram/bot/envios/<int:pk>/decision", views.BotDecisionView.as_view(), name="bot-decision"),
]
