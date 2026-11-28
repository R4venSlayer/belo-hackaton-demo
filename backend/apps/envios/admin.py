from django.contrib import admin

from .models import Envio


@admin.register(Envio)
class EnvioAdmin(admin.ModelAdmin):
    list_display = ("id", "usuario", "estado", "pais", "monto", "moneda", "ruta", "envia_usd", "riesgo_nivel", "creado")
    list_filter = ("estado", "pais", "riesgo_nivel", "ruta")
    search_fields = ("clave", "titular", "referencia")
    readonly_fields = [f.name for f in Envio._meta.fields]  # auditoría: no se edita a mano
