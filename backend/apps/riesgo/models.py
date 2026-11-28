"""Riesgo y fraude (docs/modelo_datos.md §3.4). Tablas del esquema mandale (managed = False).

El backend nunca lee ReporteFraude para decidir un envío: solo lo usan el entrenamiento y las métricas.
"""
import uuid

from django.db import models
from django.utils import timezone

from apps.operaciones.models import Operacion


class EvaluacionRiesgo(models.Model):
    class Nivel(models.TextChoices):
        BAJO = "bajo"
        MEDIO = "medio"
        ALTO = "alto"

    class Proposito(models.TextChoices):
        FAMILIA = "familia"
        COMPRA = "compra"
        SERVICIO = "servicio"
        TRABAJO = "trabajo"
        INVERSION = "inversion"
        PEDIDO_POR_MENSAJE = "pedido_por_mensaje"

    class Decision(models.TextChoices):
        CONFIRMO = "confirmo"
        CANCELO = "cancelo"
        ESPERO = "espero"
        ENVIO_PARCIAL = "envio_parcial"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    operacion = models.ForeignKey(Operacion, on_delete=models.DO_NOTHING, related_name="evaluaciones")
    puntaje = models.SmallIntegerField()
    nivel = models.CharField(max_length=10, choices=Nivel.choices)
    reglas_cumplidas = models.JSONField(default=list)
    senales_texto = models.JSONField(default=list)
    probabilidad_modelo = models.DecimalField(max_digits=5, decimal_places=4, null=True)
    version_reglas = models.CharField(max_length=20)
    version_modelo = models.CharField(max_length=40, null=True)
    perfil_snapshot = models.JSONField(default=dict)
    senales_comportamiento = models.JSONField(default=dict)
    proposito = models.CharField(max_length=30, choices=Proposito.choices, null=True)
    decision = models.CharField(max_length=20, choices=Decision.choices, null=True)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "evaluacion_riesgo"
        ordering = ["-creado_en"]


class ReporteFraude(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    operacion = models.ForeignKey(Operacion, on_delete=models.DO_NOTHING, related_name="+")
    origen = models.CharField(max_length=20)
    tipo_estafa = models.CharField(max_length=30, null=True)
    confirmado = models.BooleanField(default=False)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "reporte_fraude"
