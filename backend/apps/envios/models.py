from django.db import models


class Envio(models.Model):
    """Un envío desde que se evalúa hasta que termina. Guarda la cotización y el riesgo que vio la persona."""

    ESTADOS = [
        ("evaluado", "Evaluado"),
        ("en_pausa", "En pausa de seguridad"),
        ("completado", "Completado"),
        ("cancelado", "Cancelado"),
        ("rechazado", "Rechazado"),
    ]
    usuario = models.ForeignKey("cuentas.Usuario", on_delete=models.PROTECT, related_name="envios")
    estado = models.CharField(max_length=12, choices=ESTADOS, default="evaluado")

    # Pedido tal como lo hizo la persona
    texto_pedido = models.TextField(blank=True)
    mensaje_contexto = models.TextField(blank=True, help_text="Mensaje recibido que pedía la plata, si lo pegó")
    monto = models.DecimalField(max_digits=16, decimal_places=2)
    moneda = models.CharField(max_length=3)
    pais = models.CharField(max_length=2)
    clave_ingresada = models.CharField(max_length=80)
    nombre_indicado = models.CharField(max_length=80, blank=True)
    preferencia = models.CharField(max_length=12, default="equilibrado")

    # Resultado de la evaluación
    clave = models.CharField(max_length=80, blank=True)
    tipo_clave = models.CharField(max_length=24, blank=True)
    titular = models.CharField(max_length=120, blank=True)
    institucion = models.CharField(max_length=120, blank=True)
    evaluacion = models.JSONField(default=dict, help_text="Destinatario, rutas, riesgo y bloqueos mostrados")
    senal_ia = models.JSONField(null=True, blank=True)
    riesgo_nivel = models.CharField(max_length=6, blank=True)
    riesgo_puntaje = models.PositiveSmallIntegerField(default=0)
    vigente_hasta = models.DateTimeField(help_text="Hasta cuándo vale la cotización")
    pausa_hasta = models.DateTimeField(null=True, blank=True)
    token_segundo_canal = models.CharField(max_length=32, blank=True, help_text="Token de los botones de Telegram")
    confirmado_segundo_canal = models.DateTimeField(null=True, blank=True)

    # Ejecución
    ruta = models.CharField(max_length=10, blank=True)
    envia_usd = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    recibe_monto = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    recibe_moneda = models.CharField(max_length=3, blank=True)
    confirmaciones = models.JSONField(default=dict, blank=True)
    referencia = models.CharField(max_length=40, unique=True, null=True, blank=True)
    destinatario = models.ForeignKey(
        "cuentas.Destinatario", null=True, blank=True, on_delete=models.SET_NULL, related_name="envios"
    )
    motivo = models.CharField(max_length=200, blank=True)

    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)
    ejecutado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creado"]
        indexes = [models.Index(fields=["usuario", "estado", "-creado"], name="envio_usuario_estado")]

    def __str__(self):
        return f"#{self.pk} {self.usuario} → {self.pais} {self.monto} {self.moneda} ({self.estado})"
