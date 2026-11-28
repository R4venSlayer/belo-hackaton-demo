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

from apps.referencia.models import Pais

from .models import Preferencia, Usuario
from .perfil import perfil_de
from .serializers import DestinatarioSerializer, IngresoSerializer, PerfilSerializer, PreferenciaSerializer, RegistroSerializer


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
            usuario = Usuario.objects.create(nombre=d["nombre"], pais_residencia_id=d["pais_residencia"], segmento=d["segmento"])
            Preferencia.objects.create(usuario=usuario)
            usuario.cuenta("USD")
            usuario.cuenta(Pais.objects.get(codigo=d["pais_residencia"]).moneda_local_id)
            user = get_user_model().objects.create_user(username=str(usuario.id), email=d["email"], password=d["password"])
        login(request, user)
        return Response(PerfilSerializer(usuario, context={"user": user}).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class IngresoView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "acceso"

    @extend_schema(summary="Iniciar sesión", request=IngresoSerializer, responses=PerfilSerializer)
    def post(self, request):
        s = IngresoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        cuenta = get_user_model().objects.filter(email__iexact=s.validated_data["email"].strip()).first()
        user = authenticate(request, username=cuenta.username, password=s.validated_data["password"]) if cuenta else None
        if user is None:
            raise AuthenticationFailed("Correo o contraseña incorrectos.")
        login(request, user)
        return Response(PerfilSerializer(perfil_de(user), context={"user": user}).data)


class SalidaView(APIView):
    @extend_schema(summary="Cerrar sesión", request=None, responses={204: None})
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    @extend_schema(summary="Mi perfil y cuentas", responses=PerfilSerializer)
    def get(self, request):
        return Response(PerfilSerializer(perfil_de(request.user), context={"user": request.user}).data)


class PreferenciasView(APIView):
    @extend_schema(summary="Mis preferencias", responses=PreferenciaSerializer)
    def get(self, request):
        pref, _ = Preferencia.objects.get_or_create(usuario=perfil_de(request.user))
        return Response(PreferenciaSerializer(pref).data)

    @extend_schema(summary="Cambiar preferencias", request=PreferenciaSerializer, responses=PreferenciaSerializer)
    def patch(self, request):
        pref, _ = Preferencia.objects.get_or_create(usuario=perfil_de(request.user))
        s = PreferenciaSerializer(pref, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class DestinatariosView(generics.ListAPIView):
    serializer_class = DestinatarioSerializer
    pagination_class = None

    def get_queryset(self):
        return perfil_de(self.request.user).destinatarios.exclude(estado="bloqueado")
