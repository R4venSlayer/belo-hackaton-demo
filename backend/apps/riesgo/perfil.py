"""Perfil de riesgo desde la base (v_perfil_envios y consultas con nombre) y aporte del modelo XGBoost (R11)."""
from __future__ import annotations

import logging
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from apps.operaciones.models import Operacion
from apps.referencia import consultas

from .reglas import Perfil

log = logging.getLogger(__name__)

# Contrato de features del modelo (ml/artefactos/riesgo.joblib). El orden importa.
FEATURES = [
    "monto_usd",            # monto del envío en USD (sin comisión)
    "ratio_promedio",       # monto / promedio de envíos (0 sin historial)
    "destinatario_nuevo",   # 1 si el destinatario no tiene envíos completados (R2)
    "minutos_desde_alta",   # minutos desde destinatario.fecha_alta
    "pais_nuevo",           # 1 si nunca envió a ese país (R3)
    "pego_cuenta",          # 1 si pegó el identificador (R9)
    "cambios_pestana",      # cambios de pestaña durante el envío (R5)
]


def armar_perfil(usuario_id, destinatario, huella_hash: str | None) -> Perfil:
    p = consultas.una("perfil_envios", usuario_id=usuario_id) or {}
    conocido = consultas.una("destinatario_es_conocido", usuario_id=usuario_id, destinatario_id=destinatario.id)["conocido"]
    total_24h = consultas.una("total_a_destinatario_24h", usuario_id=usuario_id, destinatario_id=destinatario.id)["total"]
    disp = None
    if huella_hash:
        # Sin filas = dispositivo nuevo; con fila, cuenta como conocido solo si es confiable (R4).
        fila = consultas.una("dispositivo_es_conocido", usuario_id=usuario_id, huella_hash=huella_hash)
        disp = bool(fila and fila["confiable"])
    desembolso = (Operacion.objects.filter(usuario_id=usuario_id, tipo="desembolso", estado="completada")
                  .order_by("-fecha").values_list("fecha", flat=True).first())
    return Perfil(
        n_envios=p.get("n_envios") or 0,
        promedio_usd=p.get("promedio_usd"),
        umbral_usd=p.get("umbral_p95") or Decimal("300"),
        paises_conocidos=list(p.get("paises_conocidos") or []),
        destinatario_conocido=bool(conocido),
        minutos_desde_alta=int((timezone.now() - destinatario.fecha_alta).total_seconds() // 60),
        total_24h_destinatario_usd=Decimal(total_24h),
        dispositivo_conocido=disp,
        horas_desde_desembolso=round((timezone.now() - desembolso).total_seconds() / 3600, 2) if desembolso else None,
    )


def version_modelo() -> str | None:
    from .apps import RiesgoConfig

    return Path(settings.MODELO_PATH).name[:40] if RiesgoConfig.modelo is not None and settings.MODELO_PATH else None


def probabilidad_modelo(features: dict) -> Decimal | None:
    """Probabilidad 0–1 del modelo entrenado (R11). Sin modelo, o si falla, None (quedan las reglas)."""
    from .apps import RiesgoConfig

    modelo = RiesgoConfig.modelo
    if modelo is None:
        return None
    try:
        fila = [[float(features[f]) for f in FEATURES]]
        return Decimal(str(round(float(modelo.predict_proba(fila)[0][1]), 4)))
    except Exception:  # un modelo incompatible no debe tumbar los envíos
        log.exception("El modelo de riesgo falló; se usan solo reglas.")
        return None
