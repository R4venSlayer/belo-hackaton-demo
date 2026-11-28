from django.contrib import admin

from .models import EstadoRed, RegistroTitular


@admin.register(RegistroTitular)
class RegistroTitularAdmin(admin.ModelAdmin):
    list_display = ("pais", "clave", "titular", "institucion", "usuario_interno")
    list_filter = ("pais",)
    search_fields = ("clave", "titular")


@admin.register(EstadoRed)
class EstadoRedAdmin(admin.ModelAdmin):
    list_display = ("pais", "estado", "nota", "actualizado")
    list_editable = ("estado", "nota")
