import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.envios.dominio.paises import PAISES

from .models import Destinatario, Usuario

ALIAS_RE = re.compile(r"^[a-z][a-z0-9_.]{2,19}$")


class RegistroSerializer(serializers.Serializer):
    nombre = serializers.CharField(min_length=2, max_length=120)
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128, style={"input_type": "password"})
    alias = serializers.CharField(required=False, allow_blank=True, max_length=21)
    pais = serializers.ChoiceField(choices=list(PAISES), default="AR")

    def validate_email(self, v):
        v = v.strip().lower()
        if get_user_model().objects.filter(username=v).exists():
            raise serializers.ValidationError("Ya existe una cuenta con ese correo.")
        return v

    def validate_alias(self, v):
        v = (v or "").strip().lower().lstrip("$")
        if not v:
            return None
        if not ALIAS_RE.match(v):
            raise serializers.ValidationError("Usa de 3 a 20 letras minúsculas, números, punto o guion bajo, empezando con una letra.")
        if Usuario.objects.filter(alias=v).exists():
            raise serializers.ValidationError("Ese usuario ya está tomado.")
        return v

    def validate(self, attrs):
        validate_password(attrs["password"])
        return attrs


class IngresoSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})


class PerfilSerializer(serializers.ModelSerializer):
    email = serializers.SerializerMethodField()
    saldo_usd = serializers.SerializerMethodField()
    telegram_vinculado = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = ["id", "nombre", "email", "alias", "pais", "saldo_usd", "telegram_vinculado"]

    def get_email(self, obj) -> str | None:
        return obj.user.email if obj.user_id else None

    def get_saldo_usd(self, obj) -> str:
        return str(obj.cuenta("USD").saldo)

    def get_telegram_vinculado(self, obj) -> bool:
        return obj.telegram_chat_id is not None


class DestinatarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Destinatario
        fields = ["id", "apodo", "pais", "clave", "tipo_clave", "titular", "institucion", "creado", "ultimo_envio"]
