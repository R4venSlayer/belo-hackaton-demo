"""Vinculación de Telegram y endpoints del bot (autenticados con X-Service-Key + X-Chat-Id)."""
import hmac
import secrets

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Usuario
from apps.cuentas.perfil import perfil_de
from apps.envios import servicios
from apps.envios.models import Envio

from .permisos import EsBot

TTL_CODIGO = 10 * 60
MAX_INTENTOS = 5


class CodigoInvalido(ErrorNegocio):
    status_code = 400
    default_code = "codigo_invalido"
    default_detail = "El código no es válido o venció. Genera uno nuevo desde la app."


class SinVincular(ErrorNegocio):
    status_code = 403
    default_code = "sin_vincular"
    default_detail = "Este chat no está vinculado a una cuenta de Mándale. Usa /vincular con el código de la app."


def _usuario_bot(request) -> Usuario:
    if request.usuario_bot is None:
        raise SinVincular()
    return request.usuario_bot


# ---------- Desde la app (sesión) ----------
class VincularView(APIView):
    @extend_schema(
        summary="Generar código para vincular Telegram",
        request=None,
        responses=inline_serializer("CodigoTelegram", {
            "codigo": serializers.CharField(), "expira_en_segundos": serializers.IntegerField(), "enlace": serializers.URLField(),
        }),
    )
    def post(self, request):
        perfil = perfil_de(request.user)
        codigo = f"{secrets.randbelow(10**6):06d}"
        cache.set(f"tg:codigo:{codigo}", perfil.pk, TTL_CODIGO)
        return Response({
            "codigo": codigo, "expira_en_segundos": TTL_CODIGO,
            "enlace": f"https://t.me/{settings.BOT_USERNAME}?start={codigo}",
        })

    @extend_schema(summary="Desvincular Telegram", responses={204: None})
    def delete(self, request):
        perfil = perfil_de(request.user)
        perfil.telegram_chat_id = None
        perfil.save(update_fields=["telegram_chat_id"])
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------- Desde el bot ----------
class BotView(APIView):
    authentication_classes = []
    permission_classes = [EsBot]


class BotVincularView(BotView):
    @extend_schema(summary="(Bot) Vincular este chat con el código de la app",
                   request=inline_serializer("CodigoEntrada", {"codigo": serializers.CharField()}))
    def post(self, request):
        chat_id = request.headers.get("X-Chat-Id", "")
        if not chat_id.lstrip("-").isdigit():
            raise CodigoInvalido("Falta el chat de Telegram.")
        intentos = cache.get_or_set(f"tg:intentos:{chat_id}", 0, TTL_CODIGO)
        if intentos >= MAX_INTENTOS:
            raise CodigoInvalido("Demasiados intentos. Espera unos minutos y genera un código nuevo.")
        codigo = str(request.data.get("codigo", "")).strip()
        usuario_id = cache.get(f"tg:codigo:{codigo}") if codigo.isdigit() and len(codigo) == 6 else None
        if usuario_id is None:
            cache.set(f"tg:intentos:{chat_id}", intentos + 1, TTL_CODIGO)
            raise CodigoInvalido()
        cache.delete(f"tg:codigo:{codigo}")
        with transaction.atomic():
            Usuario.objects.filter(telegram_chat_id=int(chat_id)).exclude(pk=usuario_id).update(telegram_chat_id=None)
            perfil = Usuario.objects.select_for_update().get(pk=usuario_id)
            perfil.telegram_chat_id = int(chat_id)
            perfil.save(update_fields=["telegram_chat_id"])
        return Response({"nombre": perfil.nombre})


class BotResumenView(BotView):
    @extend_schema(summary="(Bot) Saldo y últimos envíos")
    def get(self, request):
        u = _usuario_bot(request)
        ultimos = u.envios.filter(estado="completado").order_by("-ejecutado_en")[:3]
        return Response({
            "nombre": u.nombre, "saldo_usd": str(u.cuenta("USD").saldo),
            "ultimos": [{"titular": e.titular or e.clave, "envia_usd": str(e.envia_usd), "referencia": e.referencia} for e in ultimos],
        })


class BotDecisionView(BotView):
    @extend_schema(summary="(Bot) Confirmar o cancelar un envío en pausa de seguridad",
                   request=inline_serializer("Decision", {"token": serializers.CharField(), "decision": serializers.ChoiceField(["confirmar", "cancelar"])}))
    def post(self, request, pk):
        u = _usuario_bot(request)
        envio = get_object_or_404(Envio, pk=pk, usuario=u)
        token = str(request.data.get("token", ""))
        if not envio.token_segundo_canal or not hmac.compare_digest(token, envio.token_segundo_canal):
            raise CodigoInvalido("Este botón ya no es válido.")
        if envio.estado != "en_pausa":
            return Response({"estado": envio.estado, "mensaje": "Este envío ya no está pendiente."})
        if request.data.get("decision") == "cancelar":
            servicios.cancelar(envio)
            return Response({"estado": "cancelado", "mensaje": "Cancelado. No se envió nada. 👍"})
        envio.confirmado_segundo_canal = timezone.now()
        envio.save(update_fields=["confirmado_segundo_canal", "actualizado"])
        return Response({"estado": envio.estado, "mensaje": "Confirmado. Vuelve a la app para terminar el envío."})
