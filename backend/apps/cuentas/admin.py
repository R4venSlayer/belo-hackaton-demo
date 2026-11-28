from django.contrib import admin

from .models import Cuenta, Destinatario, Usuario


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ("id", "nombre", "alias", "pais", "user", "telegram_chat_id", "creado")
    search_fields = ("nombre", "alias", "user__email")


@admin.register(Cuenta)
class CuentaAdmin(admin.ModelAdmin):
    list_display = ("id", "usuario", "moneda", "saldo", "actualizada")
    readonly_fields = ("saldo",)  # el saldo solo cambia por el libro contable


@admin.register(Destinatario)
class DestinatarioAdmin(admin.ModelAdmin):
    list_display = ("id", "usuario", "apodo", "pais", "clave", "titular", "ultimo_envio")
    search_fields = ("clave", "titular", "apodo")
