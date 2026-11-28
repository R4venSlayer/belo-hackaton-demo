"""Canales (docs/modelo_datos.md §3.5). Tablas del esquema mandale (managed = False)."""
import uuid

from django.db import models
from django.utils import timezone

from apps.cuentas.models import Usuario


class TokenVinculacion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="+")
    token_hash = models.CharField(max_length=64)  # se guarda el hash, nunca el token
    expira_en = models.DateTimeField()
    usado_en = models.DateTimeField(null=True)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "token_vinculacion"


class VinculoTelegram(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="vinculos_telegram")
    chat_id = models.BigIntegerField()
    activo = models.BooleanField(default=True)
    vinculado_en = models.DateTimeField(default=timezone.now)
    desvinculado_en = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "vinculo_telegram"


class Notificacion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="+")
    canal = models.CharField(max_length=20)
    tipo = models.CharField(max_length=30)
    payload = models.JSONField(default=dict)
    estado = models.CharField(max_length=20, default="pendiente")
    creado_en = models.DateTimeField(default=timezone.now)
    enviada_en = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "notificacion"
