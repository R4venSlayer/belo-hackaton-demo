"""Perfil de la persona a partir de su historial real de envíos, y aporte opcional del modelo de ML."""
from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg
from django.utils import timezone

log = logging.getLogger(__name__)

# Contrato de features del modelo (ml/artefactos/riesgo.joblib). El orden importa.
FEATURES = [
    "envia_usd",            # monto del envío en USD
    "ratio_promedio",       # envia_usd / promedio de los últimos 90 días (0 si no hay historial)
    "destinatario_nuevo",   # 1 si nunca se le envió a esta cuenta
    "nombre_no_coincide",   # 1 si el nombre escrito no coincide con el titular
    "patrones_estafa",      # cantidad de patrones R1–R6 detectados
    "hora_local",           # hora del día en que se evalúa (0–23)
    "envios_24h",           # envíos completados en las últimas 24 h
]


def promedio_envios(usuario) -> Decimal | None:
    desde = timezone.now() - timedelta(days=90)
    prom = usuario.envios.filter(estado="completado", ejecutado_en__gte=desde).aggregate(p=Avg("envia_usd"))["p"]
    return Decimal(prom).quantize(Decimal("0.01")) if prom else None


def destinatario_conocido(usuario, pais: str, clave: str | None) -> bool:
    return bool(clave) and usuario.envios.filter(estado="completado", pais=pais, clave__iexact=clave).exists()


def envios_24h(usuario) -> int:
    return usuario.envios.filter(estado="completado", ejecutado_en__gte=timezone.now() - timedelta(hours=24)).count()


def puntos_modelo(features: dict) -> int:
    """0–25 puntos según el modelo entrenado. Sin modelo, o si falla, aporta 0 (quedan las reglas)."""
    from .apps import RiesgoConfig

    modelo = RiesgoConfig.modelo
    if modelo is None:
        return 0
    try:
        fila = [[float(features[f]) for f in FEATURES]]
        prob = float(modelo.predict_proba(fila)[0][1])
        return max(0, min(25, round(prob * 25)))
    except Exception:  # un modelo incompatible no debe tumbar los envíos
        log.exception("El modelo de riesgo falló; se usan solo reglas.")
        return 0
