"""Crédito (docs/modelo_datos.md §3.8). Tablas del esquema mandale (managed = False, script db/sql/055)."""
import uuid

from django.db import models
from django.utils import timezone

from apps.cuentas.models import Cuenta, Usuario
from apps.operaciones.models import Operacion
from apps.referencia.models import Moneda, Pais


def _monto(**kw):
    return models.DecimalField(max_digits=20, decimal_places=6, **kw)


def _tasa(**kw):
    return models.DecimalField(max_digits=9, decimal_places=6, **kw)


class PerfilFinanciero(models.Model):
    usuario = models.OneToOneField(Usuario, on_delete=models.DO_NOTHING, primary_key=True, db_column="usuario_id",
                                   related_name="perfil_financiero")
    categoria_asesor = models.CharField(max_length=1)
    ingreso_mensual_verificado = _monto()
    moneda_ingreso = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda_ingreso", related_name="+")
    fuente_ingreso = models.CharField(max_length=30)
    obligaciones_mensuales = _monto(default=0)
    perfil_inversor = models.CharField(max_length=12)
    verificado_por = models.CharField(max_length=80)
    verificado_en = models.DateTimeField()
    vigente_hasta = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "perfil_financiero"


class ParametroPaisCredito(models.Model):
    pais = models.OneToOneField(Pais, on_delete=models.DO_NOTHING, primary_key=True, db_column="pais", related_name="+")
    iva_interes = _tasa()
    impuesto_desembolso = _tasa()
    tope_tea = _tasa(null=True)
    dias_arrepentimiento = models.SmallIntegerField()
    factor_punitorio = _tasa()
    fuente = models.CharField(max_length=200)

    class Meta:
        managed = False
        db_table = "parametro_pais_credito"


class TarifaCredito(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    producto = models.CharField(max_length=20)
    categoria = models.CharField(max_length=1)
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda", related_name="+")
    tna = _tasa()
    comision_otorgamiento = _tasa()
    seguro_mensual = _tasa()
    monto_min = _monto()
    monto_max = _monto()
    plazo_min_meses = models.SmallIntegerField()
    plazo_max_meses = models.SmallIntegerField()
    garantia = _tasa(null=True)
    vigente_desde = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "tarifa_credito"


class EvaluacionCredito(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="+")
    puntaje = models.SmallIntegerField()
    categoria = models.CharField(max_length=1)
    factores = models.JSONField(default=list)
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda", related_name="+")
    ingreso_considerado = _monto()
    cuota_maxima = _monto()
    limite = _monto()
    producto = models.CharField(max_length=20, null=True)
    version_reglas = models.CharField(max_length=20)
    creada_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "evaluacion_credito"


class OfertaCredito(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    evaluacion = models.ForeignKey(EvaluacionCredito, on_delete=models.DO_NOTHING, related_name="ofertas")
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="+")
    producto = models.CharField(max_length=20)
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda", related_name="+")
    monto = _monto()
    plazo_meses = models.SmallIntegerField()
    tna = _tasa()
    tea = _tasa()
    cft = _tasa()
    cuota = _monto()
    total_a_pagar = _monto()
    otorgamiento = _monto()
    impuestos = _monto()
    monto_neto = _monto()
    cronograma = models.JSONField(default=list)
    estado = models.CharField(max_length=20, default="ofrecida")
    vence_en = models.DateTimeField()
    clave_idempotencia = models.CharField(max_length=64)
    creada_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "oferta_credito"


class Credito(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="creditos")
    oferta = models.OneToOneField(OfertaCredito, on_delete=models.DO_NOTHING, related_name="credito")
    producto = models.CharField(max_length=20)
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda", related_name="+")
    monto = _monto()
    plazo_meses = models.SmallIntegerField()
    tna = _tasa()
    tea = _tasa()
    cft = _tasa()
    cuota = _monto()
    saldo_capital = _monto()
    estado = models.CharField(max_length=20, default="vigente")
    operacion_desembolso = models.OneToOneField(Operacion, on_delete=models.DO_NOTHING, related_name="+")
    cuenta_garantia = models.ForeignKey(Cuenta, on_delete=models.DO_NOTHING, null=True, related_name="+")
    monto_garantia = _monto(null=True)
    debito_automatico = models.BooleanField(default=False)
    otorgado_en = models.DateTimeField()
    cancelado_en = models.DateTimeField(null=True)
    creado_en = models.DateTimeField(default=timezone.now)
    actualizado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "credito"
        ordering = ["-otorgado_en"]


class Cuota(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    credito = models.ForeignKey(Credito, on_delete=models.DO_NOTHING, related_name="cuotas")
    numero = models.SmallIntegerField()
    vencimiento = models.DateField()
    capital = _monto()
    interes = _monto()
    iva = _monto(default=0)
    seguro = _monto(default=0)
    punitorio = _monto(default=0)
    pagado = _monto(default=0)
    estado = models.CharField(max_length=20, default="pendiente")
    pagada_en = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "cuota"
        ordering = ["numero"]

    @property
    def total(self):
        return self.capital + self.interes + self.iva + self.seguro + self.punitorio


class PagoCredito(models.Model):
    operacion = models.OneToOneField(Operacion, on_delete=models.DO_NOTHING, primary_key=True, related_name="pago_credito")
    credito = models.ForeignKey(Credito, on_delete=models.DO_NOTHING, related_name="pagos")
    monto = _monto()
    imputacion = models.JSONField(default=dict)
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "pago_credito"
