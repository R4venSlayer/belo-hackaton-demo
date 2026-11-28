from django.db import models


class RegistroTitular(models.Model):
    """Registro de titulares del entorno sandbox.

    En producción se reemplaza por la consulta de titularidad de cada red
    (DICT de Pix, consulta de CBU/CVU, directorio Bre-B, validación SPEI).
    """

    pais = models.CharField(max_length=2)
    clave = models.CharField(max_length=80, help_text="Clave normalizada, como la devuelve el validador")
    titular = models.CharField(max_length=120)
    institucion = models.CharField(max_length=120)
    usuario_interno = models.ForeignKey(
        "cuentas.Usuario", null=True, blank=True, on_delete=models.SET_NULL, related_name="cuentas_externas",
        help_text="Si la cuenta es de un usuario de Mándale, se ofrece la ruta interna gratis.",
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pais", "clave"], name="titular_unico")]
        verbose_name_plural = "registro de titulares"

    def __str__(self):
        return f"{self.pais} {self.clave} · {self.titular}"


class TasaRegistrada(models.Model):
    """Historial de tasas obtenidas en vivo. Sirve de respaldo si los servicios caen y el proceso se reinicia."""

    moneda = models.CharField(max_length=3)
    referencia = models.DecimalField(max_digits=18, decimal_places=6)
    conversion = models.DecimalField(max_digits=18, decimal_places=6)
    fuente = models.CharField(max_length=120)
    obtenida = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-obtenida"]
        indexes = [models.Index(fields=["moneda", "-obtenida"], name="tasa_moneda_fecha")]
        verbose_name_plural = "tasas registradas"

    def __str__(self):
        return f"{self.moneda} {self.referencia} ({self.fuente})"


class EstadoRed(models.Model):
    """Estado operativo de cada red local. Lo actualiza operaciones (o un monitor) desde el admin."""

    ESTADOS = [("ok", "Funcionando"), ("degradado", "Con demoras"), ("caido", "Caída")]
    pais = models.CharField(max_length=2, unique=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="ok")
    nota = models.CharField(max_length=200, blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "estado de redes"

    def __str__(self):
        return f"{self.pais}: {self.estado}"
