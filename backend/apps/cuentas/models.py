"""Usuarios y cuentas (docs/modelo_datos.md §3.2 y §3.5). Tablas del esquema mandale (managed = False).

Inicio de sesión: usuario.auth_user_id → public.auth_user (contraseña con hash Argon2, solo ahí).
"""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.referencia.models import Moneda, Pais


class Usuario(models.Model):
    class Segmento(models.TextChoices):
        MIGRANTE = "migrante"
        FREELANCER = "freelancer"
        FAMILIA = "familia"

    class Estado(models.TextChoices):
        ACTIVO = "activo"
        BLOQUEADO = "bloqueado"
        CERRADO = "cerrado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    auth_user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.DO_NOTHING, null=True,
                                     db_column="auth_user_id", related_name="usuario_mandale")
    email = models.CharField(max_length=254, unique=True)
    nombre = models.CharField(max_length=120)
    pais_residencia = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column="pais_residencia", related_name="+")
    segmento = models.CharField(max_length=20, choices=Segmento.choices)
    fecha_registro = models.DateTimeField(default=timezone.now)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ACTIVO)
    creado_en = models.DateTimeField(default=timezone.now)
    actualizado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "usuario"

    def __str__(self):
        return self.nombre

    def cuenta(self, moneda: str, tipo: str = "principal") -> "Cuenta":
        """La cuenta en esa moneda; si no existe, la crea (la usan crédito e inversiones para acreditar)."""
        cuenta, _ = Cuenta.objects.get_or_create(usuario=self, moneda_id=moneda, tipo=tipo)
        return cuenta

    def cuenta_existente(self, moneda: str, tipo: str = "principal") -> "Cuenta":
        """Solo busca: si no existe, 400 datos_invalidos ("No tienes cuenta en BOB") y nunca la crea.
        La usan los envíos para la cuenta de origen (M3 de docs/PLAN_MULTIMONEDA.md)."""
        from rest_framework.exceptions import ValidationError

        cuenta = Cuenta.objects.filter(usuario=self, moneda_id=moneda, tipo=tipo).first()
        if cuenta is None:
            raise ValidationError({"moneda_origen": [f"No tienes cuenta en {moneda}."]})
        return cuenta


class Cuenta(models.Model):
    class Tipo(models.TextChoices):
        PRINCIPAL = "principal"
        AHORRO = "ahorro"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="cuentas")
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda", related_name="+")
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.PRINCIPAL)
    saldo = models.DecimalField(max_digits=20, decimal_places=6, default=0)  # caché: lo mantiene el trigger
    version = models.IntegerField(default=0)
    creado_en = models.DateTimeField(default=timezone.now)
    actualizado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "cuenta"


class Dispositivo(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="dispositivos")
    huella_hash = models.CharField(max_length=64)
    etiqueta = models.CharField(max_length=60, null=True, blank=True)
    primer_uso = models.DateTimeField(default=timezone.now)
    ultimo_uso = models.DateTimeField(default=timezone.now)
    confiable = models.BooleanField(default=False)

    class Meta:
        managed = False
        db_table = "dispositivo"


class Destinatario(models.Model):
    class Relacion(models.TextChoices):
        FAMILIA = "familia"
        AMIGO = "amigo"
        TRABAJO = "trabajo"
        OTRO = "otro"

    class Metodo(models.TextChoices):
        BILLETERA = "billetera"
        CUENTA_BANCARIA = "cuenta_bancaria"
        QR = "qr"

    class Estado(models.TextChoices):
        ACTIVO = "activo"
        BLOQUEADO = "bloqueado"
        REPORTADO = "reportado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    usuario = models.ForeignKey(Usuario, on_delete=models.DO_NOTHING, related_name="destinatarios")
    nombre = models.CharField(max_length=120)
    pais = models.ForeignKey(Pais, on_delete=models.DO_NOTHING, db_column="pais", related_name="+")
    moneda = models.ForeignKey(Moneda, on_delete=models.DO_NOTHING, db_column="moneda", related_name="+")
    relacion = models.CharField(max_length=20, choices=Relacion.choices, null=True, blank=True)
    metodo = models.CharField(max_length=20, choices=Metodo.choices)
    identificador_enmascarado = models.CharField(max_length=40)
    identificador_hash = models.CharField(max_length=64)
    fecha_alta = models.DateTimeField(default=timezone.now)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ACTIVO)
    creado_en = models.DateTimeField(default=timezone.now)
    actualizado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "destinatario"
        ordering = ["nombre"]


class Preferencia(models.Model):
    usuario = models.OneToOneField(
        Usuario, on_delete=models.DO_NOTHING, primary_key=True, db_column="usuario_id", related_name="preferencia"
    )
    ocultar_montos_telegram = models.BooleanField(default=False)
    umbral_alerta_usd = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    idioma = models.CharField(max_length=5, default="es")

    class Meta:
        managed = False
        db_table = "preferencia"
