from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.referencia.models import Pais

from .models import Destinatario, Preferencia, Usuario


class RegistroSerializer(serializers.Serializer):
    nombre = serializers.CharField(min_length=2, max_length=120)
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128, style={"input_type": "password"})
    pais_residencia = serializers.CharField(max_length=2)
    segmento = serializers.ChoiceField(choices=Usuario.Segmento.choices)

    def validate_email(self, v):
        v = v.strip().lower()
        if get_user_model().objects.filter(email__iexact=v).exists():
            raise serializers.ValidationError("Ya existe una cuenta con ese correo.")
        return v

    def validate_pais_residencia(self, v):
        v = v.upper()
        if not Pais.objects.filter(codigo=v, activo=True).exists():
            raise serializers.ValidationError("País no disponible.")
        return v

    def validate(self, attrs):
        validate_password(attrs["password"])
        return attrs


class IngresoSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})


class PerfilSerializer(serializers.ModelSerializer):
    pais_residencia = serializers.CharField(source="pais_residencia_id")
    email = serializers.SerializerMethodField()
    cuentas = serializers.SerializerMethodField()
    telegram_vinculado = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = ["id", "nombre", "email", "pais_residencia", "segmento", "estado", "fecha_registro", "cuentas", "telegram_vinculado"]

    def get_email(self, obj) -> str | None:
        user = self.context.get("user")
        return user.email if user else None

    def get_cuentas(self, obj) -> list:
        return [{"moneda": c.moneda_id, "tipo": c.tipo, "saldo": str(c.saldo)} for c in obj.cuentas.order_by("moneda")]

    def get_telegram_vinculado(self, obj) -> bool:
        from apps.telegram.models import VinculoTelegram

        return VinculoTelegram.objects.filter(usuario=obj, activo=True).exists()


class DestinatarioSerializer(serializers.ModelSerializer):
    pais = serializers.CharField(source="pais_id")
    moneda = serializers.CharField(source="moneda_id")

    class Meta:
        model = Destinatario
        fields = ["id", "nombre", "pais", "moneda", "relacion", "metodo", "identificador_enmascarado", "fecha_alta", "estado"]


class PreferenciaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Preferencia
        fields = ["ocultar_montos_telegram", "umbral_alerta_usd", "idioma"]
