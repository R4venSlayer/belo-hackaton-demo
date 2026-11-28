from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Usuario
from .perfil import perfil_de
from .serializers import DestinatarioSerializer, IngresoSerializer, PerfilSerializer, RegistroSerializer


@extend_schema(
    summary="Estado del servicio",
    responses=inline_serializer("Salud", {"ok": serializers.BooleanField()}),
)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def salud(request):
    return Response({"ok": True})


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Entrega la cookie csrftoken que el frontend devuelve en X-CSRFToken."""

    permission_classes = [AllowAny]

    @extend_schema(summary="Obtener cookie CSRF", responses=inline_serializer("Csrf", {"ok": serializers.BooleanField()}))
    def get(self, request):
        return Response({"ok": True})


@method_decorator(csrf_protect, name="dispatch")
class RegistroView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "acceso"

    @extend_schema(summary="Crear cuenta", request=RegistroSerializer, responses={201: PerfilSerializer})
    def post(self, request):
        s = RegistroSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        with transaction.atomic():
            user = get_user_model().objects.create_user(username=d["email"], email=d["email"], password=d["password"])
            perfil = Usuario.objects.create(user=user, nombre=d["nombre"], alias=d.get("alias"), pais=d["pais"])
            perfil.cuenta("USD")
        login(request, user)
        return Response(PerfilSerializer(perfil).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class IngresoView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "acceso"

    @extend_schema(summary="Iniciar sesión", request=IngresoSerializer, responses=PerfilSerializer)
    def post(self, request):
        s = IngresoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = authenticate(request, username=s.validated_data["email"].strip().lower(), password=s.validated_data["password"])
        if user is None:
            raise AuthenticationFailed("Correo o contraseña incorrectos.")
        login(request, user)
        return Response(PerfilSerializer(perfil_de(user)).data)


class SalidaView(APIView):
    @extend_schema(summary="Cerrar sesión", request=None, responses={204: None})
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    @extend_schema(summary="Mi perfil y saldo", responses=PerfilSerializer)
    def get(self, request):
        return Response(PerfilSerializer(perfil_de(request.user)).data)


class DestinatariosView(generics.ListAPIView):
    serializer_class = DestinatarioSerializer
    pagination_class = None

    def get_queryset(self):
        return perfil_de(self.request.user).destinatarios.all()


class DestinatarioView(generics.DestroyAPIView):
    serializer_class = DestinatarioSerializer

    def get_queryset(self):
        return perfil_de(self.request.user).destinatarios.all()
