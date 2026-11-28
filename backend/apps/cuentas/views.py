"""Autenticación, perfil, preferencias, destinatarios y catálogos (docs/contratos_api.md §2, §4, §5.8, §6)."""
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.referencia.models import Categoria, Moneda, Pais
from apps.riesgo.reglas import PROPOSITOS
from apps.telegram.models import VinculoTelegram
from apps.telegram.permisos import PersonaOBotVinculado, SoloPersona

from . import destinatarios as servicio_destinatarios
from .errores import ErrorNegocio
from .models import Preferencia
from .perfil import perfil_de
from .serializers import DestinatarioEntrada, PreferenciaSerializer, TokenEntrada

EXPIRA_ACCESO = int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds())


@extend_schema(summary="Estado del servicio", responses=inline_serializer("Salud", {"ok": serializers.BooleanField()}))
@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def salud(request):
    return Response({"ok": True})


# ---------- §2.1 Autenticación (OAuth2 con JWT) ----------
class OrigenNoPermitido(ErrorNegocio):
    status_code = 403
    default_code = "origen_no_permitido"
    default_detail = "Falta el encabezado X-Requested-With: mandale-pwa."


class CredencialesInvalidas(ErrorNegocio):
    status_code = 401
    default_code = "credenciales_invalidas"
    default_detail = "Correo o contraseña incorrectos."


class SesionExpirada(ErrorNegocio):
    status_code = 401
    default_code = "sesion_expirada"
    default_detail = "La sesión expiró. Inicia sesión de nuevo."


def exigir_origen(request):
    if request.headers.get("X-Requested-With") != "mandale-pwa":
        raise OrigenNoPermitido()


def poner_cookie(respuesta: Response, refresh: str) -> None:
    c = settings.REFRESH_COOKIE
    respuesta.set_cookie(c["key"], refresh, max_age=c["max_age"], path=c["path"], secure=c["secure"],
                         httponly=c["httponly"], samesite=c["samesite"])


def borrar_cookie(respuesta: Response) -> None:
    c = settings.REFRESH_COOKIE
    respuesta.set_cookie(c["key"], "", max_age=0, path=c["path"], secure=c["secure"], httponly=c["httponly"], samesite=c["samesite"])


class AuthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]


class TokenView(AuthView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(summary="Iniciar sesión", request=TokenEntrada)
    def post(self, request):
        exigir_origen(request)
        s = TokenEntrada(data=request.data)
        s.is_valid(raise_exception=True)
        email = s.validated_data["email"].strip().lower()
        cuenta = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
        user = authenticate(request, username=cuenta.username, password=s.validated_data["password"]) if cuenta else None
        perfil = getattr(user, "usuario_mandale", None) if user else None
        if user is None or perfil is None:
            raise CredencialesInvalidas()  # mismo mensaje si el correo no existe o la contraseña es incorrecta
        refresh = RefreshToken.for_user(user)
        r = Response({
            "access": str(refresh.access_token), "token_type": "Bearer", "expires_in": EXPIRA_ACCESO,
            "usuario": {"id": str(perfil.id), "nombre": perfil.nombre, "pais": perfil.pais_residencia_id},
        })
        poner_cookie(r, str(refresh))
        return r


class RenovarView(AuthView):
    @extend_schema(summary="Renovar el token de acceso (rota el de renovación)", request=None)
    def post(self, request):
        exigir_origen(request)
        cookie = request.COOKIES.get(settings.REFRESH_COOKIE["key"])
        if not cookie:
            raise SesionExpirada()
        s = TokenRefreshSerializer(data={"refresh": cookie})
        try:
            s.is_valid(raise_exception=True)
        except Exception:  # vencido, revocado, ya usado (lista negra) o inválido
            raise SesionExpirada()
        r = Response({"access": s.validated_data["access"], "token_type": "Bearer", "expires_in": EXPIRA_ACCESO})
        poner_cookie(r, s.validated_data["refresh"])
        return r


class SalirView(AuthView):
    @extend_schema(summary="Cerrar sesión", request=None, responses={204: None})
    def post(self, request):
        exigir_origen(request)
        cookie = request.COOKIES.get(settings.REFRESH_COOKIE["key"])
        if cookie:
            try:
                RefreshToken(cookie).blacklist()
            except TokenError:
                pass
        r = Response(status=status.HTTP_204_NO_CONTENT)
        borrar_cookie(r)
        return r


class MeView(APIView):
    permission_classes = [PersonaOBotVinculado]

    @extend_schema(summary="Datos de la persona autenticada")
    def get(self, request):
        u = perfil_de(request.user)
        return Response({
            "id": str(u.id), "nombre": u.nombre, "email": u.email, "pais": u.pais_residencia_id,
            "segmento": u.segmento, "telegram_vinculado": VinculoTelegram.objects.filter(usuario=u, activo=True).exists(),
        })


# ---------- §5.8 Preferencias ----------
class PreferenciasView(APIView):
    permission_classes = [SoloPersona]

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


# ---------- §6 Destinatarios ----------
class DestinatariosView(APIView):
    permission_classes = [SoloPersona]

    @extend_schema(summary="Mis destinatarios")
    def get(self, request):
        return Response({"destinatarios": servicio_destinatarios.listar(perfil_de(request.user))})

    @extend_schema(summary="Agregar un destinatario", request=DestinatarioEntrada)
    def post(self, request):
        s = DestinatarioEntrada(data=request.data)
        s.is_valid(raise_exception=True)
        datos, creado = servicio_destinatarios.crear(perfil_de(request.user), **s.validated_data)
        return Response(datos, status=status.HTTP_201_CREATED if creado else status.HTTP_200_OK)


# ---------- §4 Catálogos ----------
@extend_schema(summary="Países, monedas, categorías y propósitos")
@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def catalogos(request):
    return Response({
        "paises": [{"codigo": p.codigo, "nombre": p.nombre, "moneda_local": p.moneda_local_id}
                   for p in Pais.objects.filter(activo=True).order_by("codigo")],
        "monedas": [{"codigo": m.codigo, "nombre": m.nombre, "decimales": m.decimales, "es_digital": m.es_digital}
                    for m in Moneda.objects.order_by("codigo")],
        "categorias": [{"codigo": c.codigo, "nombre": c.nombre} for c in Categoria.objects.order_by("codigo")],
        "propositos": PROPOSITOS,
    })
