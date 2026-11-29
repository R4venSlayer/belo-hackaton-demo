"""Inversiones (docs/modelo_datos.md §3.9). Tablas del esquema mandale (managed = False, script db/sql/057).

valor_cuota y posicion_fondo tienen clave compuesta: se leen con el ORM y se escriben con SQL (valores.py, servicios.py).
"""
import uuid

from django.db import models
from django.utils import timezone

from apps.cuentas.models import Usuario
from apps.operaciones.models import Operacion
from apps.referencia.models import Moneda

PERFILES = ["conservador", "moderado", "agresivo"]


class Fondo(models.Model):
    codigo = models.CharField(max_length=30, primary_key=True)
    nombre = models.CharField(max_length=80)
    tipo = models.CharField(max_length=20)
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda", related_name="+")
    riesgo = models.SmallIntegerField()
    perfil_minimo = models.CharField(max_length=12)
    honorarios_anual = models.DecimalField(max_digits=9, decimal_places=6)
    comision_suscripcion = models.DecimalField(max_digits=9, decimal_places=6, default=0)
    comision_rescate = models.DecimalField(max_digits=9, decimal_places=6, default=0)
    dias_rescate_penalizado = models.SmallIntegerField(default=0)
    dias_liquidacion = models.SmallIntegerField()
    hora_corte = models.TimeField()
    zona_horaria = models.CharField(max_length=40)
    minimo = models.DecimalField(max_digits=20, decimal_places=6)
    categoria_referencia = models.CharField(max_length=30)
    descripcion = models.CharField(max_length=300)
    activo = models.BooleanField(default=True)

    class Meta:
        managed = False
        db_table = "fondo"
        ordering = ["riesgo"]


class ValorCuota(models.Model):
    pk = models.CompositePrimaryKey("fondo", "fecha")
    fondo = models.ForeignKey(Fondo, on_delete=models.DO_NOTHING, db_column="fondo", related_name="valores")
    fecha = models.DateField()
    valor = models.DecimalField(max_digits=20, decimal_places=6)
    fuente = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = "valor_cuota"
        ordering = ["fecha"]


class OrdenFondo(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="ordenes_fondo")
    fondo = models.ForeignKey(Fondo, on_delete=models.DO_NOTHING, db_column="fondo", related_name="ordenes")
    tipo = models.CharField(max_length=20)
    estado = models.CharField(max_length=20, default="pendiente")
    monto = models.DecimalField(max_digits=20, decimal_places=6, null=True)
    cuotapartes = models.DecimalField(max_digits=20, decimal_places=6, null=True)
    valor_cuota = models.DecimalField(max_digits=20, decimal_places=6, null=True)
    comision = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    operacion = models.OneToOneField(Operacion, on_delete=models.DO_NOTHING, null=True, related_name="orden_fondo")
    solicitada_en = models.DateTimeField(default=timezone.now)
    fecha_concertacion = models.DateField(null=True)
    fecha_liquidacion = models.DateField(null=True)
    clave_idempotencia = models.CharField(max_length=64)

    class Meta:
        managed = False
        db_table = "orden_fondo"
        ordering = ["solicitada_en"]


class PosicionFondo(models.Model):
    pk = models.CompositePrimaryKey("usuario", "fondo")
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="posiciones_fondo")
    fondo = models.ForeignKey(Fondo, on_delete=models.DO_NOTHING, db_column="fondo", related_name="+")
    cuotapartes = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    costo_total = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    actualizado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "posicion_fondo"
