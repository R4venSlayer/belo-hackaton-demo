from django.contrib import admin

from .models import Movimiento


@admin.register(Movimiento)
class MovimientoAdmin(admin.ModelAdmin):
    list_display = ("id", "cuenta", "tipo", "monto", "saldo_resultante", "envio", "creado")
    list_filter = ("tipo",)
    readonly_fields = [f.name for f in Movimiento._meta.fields]  # el libro contable no se edita a mano

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
