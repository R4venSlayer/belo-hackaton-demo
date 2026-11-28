from django.urls import path

from . import views

urlpatterns = [
    path("ia/interpretar", views.InterpretarView.as_view(), name="ia-interpretar"),
]
