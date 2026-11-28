from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.envios.dominio.paises import PAISES

from .models import EstadoRed
from .tasas import obtener_tasa


class PaisesView(APIView):
    @extend_schema(
        summary="Países, redes, estado operativo y tasa vigente",
        responses=inline_serializer("Pais", {"codigo": serializers.CharField(), "nombre": serializers.CharField()}, many=True),
    )
    def get(self, request):
        estados = {e.pais: e for e in EstadoRed.objects.all()}
        datos = []
        for codigo, p in PAISES.items():
            t = obtener_tasa(p["moneda"])
            e = estados.get(codigo)
            datos.append({
                "codigo": codigo, **p,
                "estado_red": e.estado if e else "ok", "nota_red": e.nota if e else "",
                "tasa": {
                    "referencia": str(t.referencia), "conversion": str(t.conversion), "fuente": t.fuente,
                    "actualizada": t.actualizada.isoformat() if t.actualizada else None, "en_vivo": t.en_vivo,
                },
            })
        return Response(datos)
