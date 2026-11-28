from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response


@extend_schema(
    summary="Estado del servicio",
    responses=inline_serializer("Salud", {"ok": serializers.BooleanField()}),
)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def salud(request):
    return Response({"ok": True})
