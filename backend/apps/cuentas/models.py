from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q


class Usuario(models.Model):
    """Perfil de la persona. El login usa el User de Django; este modelo guarda los datos de Mándale."""

    nombre = models.CharField(max_length=120)
    telegram_chat_id = models.BigIntegerField(null=True, blank=True, unique=True)
    creado = models.DateTimeField(auto_now_add=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="perfil"
    )
    alias = models.CharField(
        max_length=20, unique=True, null=True, blank=True, help_text="Usuario público para recibir: $alias"
    )
    pais = models.CharField(max_length=2, default="AR")

    def __str__(self):
        return f"{self.nombre} (${self.alias})" if self.alias else self.nombre

    def cuenta(self, moneda: str = "USD") -> "Cuenta":
        cuenta, _ = Cuenta.objects.get_or_create(usuario=self, moneda=moneda)
        return cuenta


class Cuenta(models.Model):
    """Cuenta por moneda. Hoy solo USD (dólares digitales)."""

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="cuentas")
    moneda = models.CharField(max_length=3, default="USD")
    saldo = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["usuario", "moneda"], name="cuenta_unica_por_moneda"),
            models.CheckConstraint(condition=Q(saldo__gte=0), name="saldo_no_negativo"),
        ]

    def __str__(self):
        return f"{self.usuario} · {self.moneda} {self.saldo}"


class Destinatario(models.Model):
    """Cuenta a la que la persona ya envió (se guarda al completar un envío)."""

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="destinatarios")
    apodo = models.CharField(max_length=80, blank=True)
    pais = models.CharField(max_length=2)
    clave = models.CharField(max_length=80)
    tipo_clave = models.CharField(max_length=24)
    titular = models.CharField(max_length=120, blank=True)
    institucion = models.CharField(max_length=120, blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    ultimo_envio = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["usuario", "pais", "clave"], name="destinatario_unico")]
        ordering = ["-ultimo_envio", "-creado"]

    def __str__(self):
        return f"{self.apodo or self.titular} · {self.pais} {self.clave}"
