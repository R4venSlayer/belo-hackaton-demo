from django.db import models


class Usuario(models.Model):
    """Usuario de la demo. Modelo inicial: el equipo lo amplía según los contratos."""

    nombre = models.CharField(max_length=120)
    telegram_chat_id = models.BigIntegerField(null=True, blank=True, unique=True)
    creado = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nombre
