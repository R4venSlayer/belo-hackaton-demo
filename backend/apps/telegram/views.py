"""Vinculación de Telegram (bot/PLAN.md §5.1) sobre token_vinculacion y vinculo_telegram.

1. La app pide un token (POST /telegram/vincular): se guarda solo su hash, vence en 10 minutos.
2. El bot lo recibe con /start <token> y llama a POST /telegram/confirmar {token, chat_id}.
"""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.perfil import perfil_de

from .autenticacion import chat_id_de, es_bot
from .models import TokenVinculacion, VinculoTelegram
from .permisos import EsBot

VIGENCIA_TOKEN = timedelta(minutes=10)


class ErrorToken(ErrorNegocio):
    status_code = 400
    default_code = "token_invalido"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class VincularView(APIView):
    """Desde la app (sesión): genera el enlace para vincular Telegram."""

    @extend_schema(summary="Generar enlace para vincular Telegram", request=None, responses=inline_serializer("TokenTelegram", {
        "token": serializers.CharField(), "enlace": serializers.URLField(), "expira_en": serializers.DateTimeField(),
    }))
    def post(self, request):
        usuario = perfil_de(request.user)
        token = secrets.token_urlsafe(12)  # caracteres válidos para /start de Telegram
        expira = timezone.now() + VIGENCIA_TOKEN
        TokenVinculacion.objects.create(usuario=usuario, token_hash=_hash(token), expira_en=expira)
        return Response({"token": token, "enlace": f"https://t.me/{settings.BOT_USERNAME}?start={token}", "expira_en": expira})


class ConfirmarView(APIView):
    """Desde el bot: /start <token>."""

    permite_bot_sin_vincular = True
    permission_classes = [EsBot]

    @extend_schema(
        summary="(Bot) Confirmar la vinculación con el token de la app",
        request=inline_serializer("ConfirmarToken", {"token": serializers.CharField(), "chat_id": serializers.IntegerField()}),
        responses=inline_serializer("Vinculado", {"vinculado": serializers.BooleanField(), "nombre": serializers.CharField()}),
    )
    def post(self, request):
        token = str(request.data.get("token") or "")
        try:
            chat_id = int(request.data.get("chat_id"))
        except (TypeError, ValueError):
            raise ErrorToken("Falta el chat de Telegram.")
        encabezado = chat_id_de(request)
        if encabezado is not None and encabezado != chat_id:
            raise ErrorToken("El chat no coincide con el encabezado X-Chat-Id.")
        ahora = timezone.now()
        with transaction.atomic():
            tv = TokenVinculacion.objects.select_for_update().filter(token_hash=_hash(token)).select_related("usuario").first()
            if tv is None:
                raise ErrorToken("Ese enlace no es válido. Genera uno nuevo desde la app.", extra={"error": "token_invalido"})
            if tv.usado_en is not None:
                raise ErrorToken("Ese enlace ya se usó.", extra={"error": "token_usado"})
            if tv.expira_en < ahora:
                raise ErrorToken("Ese enlace venció. Genera uno nuevo desde la app.", extra={"error": "token_vencido"})
            TokenVinculacion.objects.filter(pk=tv.pk).update(usado_en=ahora)
            # Un chat activo por persona y una persona por chat.
            VinculoTelegram.objects.filter(activo=True, chat_id=chat_id).update(activo=False, desvinculado_en=ahora)
            VinculoTelegram.objects.filter(activo=True, usuario=tv.usuario).update(activo=False, desvinculado_en=ahora)
            VinculoTelegram.objects.create(usuario=tv.usuario, chat_id=chat_id, vinculado_en=ahora)
        return Response({"vinculado": True, "nombre": tv.usuario.nombre.split()[0]})


class DesvincularView(APIView):
    """Desde el bot (chat vinculado) o desde la app (sesión)."""

    @extend_schema(summary="Desvincular Telegram", request=None,
                   responses=inline_serializer("Desvinculado", {"desvinculado": serializers.BooleanField()}))
    def post(self, request):
        ahora = timezone.now()
        vinculos = VinculoTelegram.objects.filter(activo=True)
        vinculos = vinculos.filter(chat_id=chat_id_de(request)) if es_bot(request) else vinculos.filter(usuario=perfil_de(request.user))
        vinculos.update(activo=False, desvinculado_en=ahora)
        return Response({"desvinculado": True})
