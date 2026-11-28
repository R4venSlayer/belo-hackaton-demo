from django.conf import settings
from django.db import connection
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.telegram.permisos import SoloBot


class ReiniciarDemoView(APIView):
    permission_classes = [SoloBot]

    def post(self, request):
        if not (settings.DEBUG or settings.DEMO_HABILITADA):
            raise NotFound()
        with connection.cursor() as cursor:
            cursor.execute("SELECT mandale.reiniciar_demo()")
        return Response({"reiniciado": True})
