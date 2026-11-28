from rest_framework import serializers

from apps.referencia.models import Pais

from .models import Destinatario, Preferencia


class TokenEntrada(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})


class PreferenciaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Preferencia
        fields = ["ocultar_montos_telegram", "umbral_alerta_usd", "idioma"]


class DestinatarioEntrada(serializers.Serializer):
    """docs/contratos_api.md §6: el identificador completo solo entra; se guarda enmascarado y con hash."""

    nombre = serializers.CharField(max_length=120)
    pais = serializers.CharField(max_length=2)
    relacion = serializers.ChoiceField(choices=Destinatario.Relacion.choices, required=False, allow_null=True, default=None)
    metodo = serializers.ChoiceField(choices=Destinatario.Metodo.choices)
    identificador = serializers.CharField(max_length=120, write_only=True)
    pego_identificador = serializers.BooleanField(required=False, default=False)

    def validate_pais(self, v):
        v = v.upper()
        if not Pais.objects.filter(codigo=v, activo=True).exists():
            raise serializers.ValidationError("País no disponible.")
        return v
