from datetime import date

from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.envios.dominio.cotizacion import Tasa
from apps.envios.dominio.paises import PAISES
from apps.referencia.models import Pais

from .integraciones import mercado
from .integraciones.feriados import feriados
from .integraciones.http import ServicioNoDisponible
from .tasas import obtener_tasa
from .titulares import estado_red


def tasa_dict(t: Tasa) -> dict:
    return {
        "referencia": str(t.referencia), "conversion": str(t.conversion), "fuente": t.fuente,
        "actualizada": t.actualizada.isoformat() if t.actualizada else None, "en_vivo": t.en_vivo,
    }


class PaisesView(APIView):
    @extend_schema(
        summary="Países, redes, estado operativo y tasa vigente",
        responses=inline_serializer("Pais", {"codigo": serializers.CharField(), "nombre": serializers.CharField()}, many=True),
    )
    def get(self, request):
        hoy = timezone.localdate()
        datos = []
        for pais in Pais.objects.filter(activo=True).order_by("codigo"):
            codigo, p = pais.codigo, PAISES[pais.codigo]
            datos.append({
                "codigo": codigo, **p, "nombre": pais.nombre, "moneda": pais.moneda_local_id,
                "estado_red": estado_red(codigo),
                "feriado_hoy": hoy in feriados(codigo, hoy.year),
                "tasa": tasa_dict(obtener_tasa(p["moneda"])),
            })
        return Response(datos)


def _seguro(fn):
    try:
        valor, fresco = fn()
        return {"datos": valor, "en_vivo": fresco}
    except ServicioNoDisponible:
        return {"datos": None, "en_vivo": False}


class MercadoView(APIView):
    @extend_schema(
        summary="Mercado en vivo: dólar digital por país, dólar en Argentina y TRM de Colombia",
        responses=inline_serializer("Mercado", {"fecha": serializers.DateField()}),
    )
    def get(self, request):
        return Response({
            "fecha": date.today().isoformat(),
            "dolar_digital": {p["moneda"]: tasa_dict(obtener_tasa(p["moneda"])) for p in PAISES.values()},
            "argentina": _seguro(mercado.dolares_argentina),
            "colombia_trm": _seguro(mercado.trm_colombia),
            "referencia": _seguro(mercado.referencias_usd),
            "fuentes": [
                {"nombre": "CriptoYa", "url": "https://criptoya.com", "uso": "Precio de USDT por exchange"},
                {"nombre": "ExchangeRate-API", "url": "https://www.exchangerate-api.com", "uso": "Tasa de referencia"},
                {"nombre": "DolarApi", "url": "https://dolarapi.com", "uso": "Dólar en Argentina"},
                {"nombre": "datos.gov.co", "url": "https://www.datos.gov.co", "uso": "TRM oficial de Colombia"},
                {"nombre": "BrasilAPI", "url": "https://brasilapi.com.br", "uso": "Titular de claves Pix de empresas (CNPJ)"},
                {"nombre": "Nager.Date", "url": "https://date.nager.at", "uso": "Feriados para días hábiles"},
            ],
        })
