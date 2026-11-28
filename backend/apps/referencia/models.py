"""Referencia (docs/modelo_datos.md §3.1). Tablas del esquema mandale: las crea db/sql/, no Django."""
import uuid

from django.db import models


class Moneda(models.Model):
    codigo = models.CharField(max_length=4, primary_key=True)
    nombre = models.CharField(max_length=50)
    decimales = models.SmallIntegerField()
    es_digital = models.BooleanField()

    class Meta:
        managed = False
        db_table = "moneda"

    def __str__(self):
        return self.codigo


class Pais(models.Model):
    codigo = models.CharField(max_length=2, primary_key=True)
    nombre = models.CharField(max_length=80)
    moneda_local = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda_local", related_name="+")
    activo = models.BooleanField()

    class Meta:
        managed = False
        db_table = "pais"
        ordering = ["codigo"]

    def __str__(self):
        return self.nombre


class Categoria(models.Model):
    codigo = models.CharField(max_length=30, primary_key=True)
    nombre = models.CharField(max_length=50)

    class Meta:
        managed = False
        db_table = "categoria"


class Comercio(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    nombre = models.CharField(max_length=120)
    categoria = models.ForeignKey(Categoria, on_delete=models.DO_NOTHING, db_column="categoria")
    pais = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column="pais", null=True)
    es_suscripcion = models.BooleanField()

    class Meta:
        managed = False
        db_table = "comercio"


class TasaCambio(models.Model):
    id = models.BigAutoField(primary_key=True)
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda")
    unidades_por_usd = models.DecimalField(max_digits=20, decimal_places=6)
    vigente_desde = models.DateTimeField()
    fuente = models.CharField(max_length=30)

    class Meta:
        managed = False
        db_table = "tasa_cambio"
        ordering = ["-vigente_desde"]
