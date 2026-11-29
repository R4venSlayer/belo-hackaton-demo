"""Operaciones y libro mayor (docs/modelo_datos.md §3.3, §3.7). Tablas del esquema mandale (managed = False)."""
import uuid

from django.db import models
from django.utils import timezone

from apps.cuentas.models import Cuenta, Destinatario, Dispositivo, Usuario
from apps.referencia.models import Categoria, Comercio, Moneda


class Operacion(models.Model):
    class Tipo(models.TextChoices):
        INGRESO = "ingreso"
        ENVIO = "envio"
        GASTO = "gasto"
        RECARGA = "recarga"
        CONVERSION = "conversion"
        DESEMBOLSO = "desembolso"
        PAGO_CREDITO = "pago_credito"
        SUSCRIPCION = "suscripcion"
        RESCATE = "rescate"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente"
        PAUSADA = "pausada"
        COMPLETADA = "completada"
        CANCELADA = "cancelada"
        FALLIDA = "fallida"

    class Ruta(models.TextChoices):
        DOLAR_DIGITAL_QR = "dolar_digital_qr"
        TRANSFERENCIA_BANCARIA = "transferencia_bancaria"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="operaciones")
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    estado = models.CharField(max_length=20, choices=Estado.choices)
    monto_origen = models.DecimalField(max_digits=20, decimal_places=6)
    moneda_origen = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda_origen", related_name="+")
    monto_destino = models.DecimalField(max_digits=20, decimal_places=6, null=True)
    moneda_destino = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda_destino", null=True, related_name="+")
    monto_usd = models.DecimalField(max_digits=20, decimal_places=6)
    tasa_aplicada = models.DecimalField(max_digits=20, decimal_places=6, null=True)
    comision_usd = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    ruta = models.CharField(max_length=30, choices=Ruta.choices, null=True)
    destinatario = models.ForeignKey(Destinatario, on_delete=models.DO_NOTHING, null=True, related_name="operaciones")
    comercio = models.ForeignKey(Comercio, on_delete=models.DO_NOTHING, null=True, related_name="+")
    categoria = models.ForeignKey(Categoria, on_delete=models.DO_NOTHING, db_column="categoria", null=True, related_name="+")
    descripcion = models.CharField(max_length=200, null=True)
    mensaje = models.CharField(max_length=200, null=True)
    dispositivo = models.ForeignKey(Dispositivo, on_delete=models.DO_NOTHING, null=True, related_name="+")
    operacion_padre = models.ForeignKey("self", on_delete=models.DO_NOTHING, null=True, related_name="hijas")
    disponible_desde = models.DateTimeField(null=True)
    clave_idempotencia = models.CharField(max_length=64)
    fecha = models.DateTimeField(default=timezone.now)
    completada_en = models.DateTimeField(null=True)
    creado_en = models.DateTimeField(default=timezone.now)
    actualizado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "operacion"
        ordering = ["-fecha"]


class Asiento(models.Model):
    id = models.BigAutoField(primary_key=True)  # GENERATED ALWAYS AS IDENTITY: Django no lo envía
    operacion = models.ForeignKey(Operacion, on_delete=models.DO_NOTHING, related_name="asientos")
    cuenta = models.ForeignKey(Cuenta, on_delete=models.DO_NOTHING, related_name="asientos")
    monto = models.DecimalField(max_digits=20, decimal_places=6)
    saldo_resultante = models.DecimalField(max_digits=20, decimal_places=6, default=0)  # lo calcula el trigger
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "asiento"
        ordering = ["creado_en", "id"]
