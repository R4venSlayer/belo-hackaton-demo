from django.db import models


class Movimiento(models.Model):
    """Libro contable: cada cambio de saldo deja un movimiento con el saldo resultante."""

    TIPOS = [
        ("deposito", "Depósito"),
        ("envio", "Envío"),
        ("recepcion", "Recepción"),
        ("reverso", "Reverso"),
        ("ajuste", "Ajuste"),  # saldo inicial u operaciones internas; no cuenta como depósito
    ]
    cuenta = models.ForeignKey("cuentas.Cuenta", on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=10, choices=TIPOS)
    monto = models.DecimalField(max_digits=14, decimal_places=2, help_text="Positivo entra, negativo sale")
    saldo_resultante = models.DecimalField(max_digits=14, decimal_places=2)
    envio = models.ForeignKey("envios.Envio", null=True, blank=True, on_delete=models.PROTECT, related_name="movimientos")
    descripcion = models.CharField(max_length=200, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado", "-id"]

    def __str__(self):
        return f"{self.tipo} {self.monto} → {self.saldo_resultante}"
