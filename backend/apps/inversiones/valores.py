"""Calendario de los fondos y publicación del valor cuota (docs/PLAN_CREDITO_E_INVERSIONES.md §6.2 y §6.3).

- Los fondos operan en Argentina: días hábiles con los feriados de Nager.Date (AR).
- El valor cuota de un día se publica al cierre (18:00 de Buenos Aires). Antes de eso nadie conoce el precio.
- Cada fondo sigue la mediana de la variación diaria de los fondos reales de su categoría (ArgentinaDatos).
  Sin red o sin datos suficientes: un modelo determinista con semilla por fondo y fecha.
"""
from __future__ import annotations

import logging
import math
import random
import re
import statistics
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import connection
from django.utils import timezone

from apps.proveedor.integraciones.feriados import es_habil
from apps.proveedor.integraciones.http import ServicioNoDisponible, con_cache, obtener_json

from .models import Fondo, ValorCuota

log = logging.getLogger(__name__)

PAIS = "AR"
ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
PUBLICACION = time(18, 0)
BASE = "https://api.argentinadatos.com/v1"
USD = re.compile(r"d[oó]lar|usd|u\$s", re.I)
MIN_FONDOS = 20
CATEGORIAS = {"liquidez_usd": ("mercadoDinero", True), "renta_fija_usd": ("rentaFija", True),
              "acciones_ar_usd": ("rentaVariable", False)}
# Respaldo: variación media mensual y desvío diario (los mismos de ml/personas_credito.py)
MODELO = {"liquidez_usd": (0.0008, 0.0), "renta_fija_usd": (0.003, 0.0005), "acciones_ar_usd": (0.005, 0.012)}
DIAS_HABILES_MES = 21


def ahora_local() -> datetime:
    return timezone.now().astimezone(ZONA)


def habil(d: date) -> bool:
    return es_habil(PAIS, d)


def siguiente_habil(d: date) -> date:
    d += timedelta(days=1)
    while not habil(d):
        d += timedelta(days=1)
    return d


def anterior_habil(d: date) -> date:
    d -= timedelta(days=1)
    while not habil(d):
        d -= timedelta(days=1)
    return d


def sumar_habiles(d: date, n: int) -> date:
    for _ in range(n):
        d = siguiente_habil(d)
    return d


def publicado(fecha: date) -> bool:
    """¿Ya pasó el cierre de ese día? (el valor cuota se conoce recién entonces)."""
    return ahora_local() >= datetime.combine(fecha, PUBLICACION, tzinfo=ZONA)


def ultimo_dia_publicable() -> date:
    hoy = ahora_local().date()
    if habil(hoy) and publicado(hoy):
        return hoy
    return anterior_habil(hoy)


def valor(fondo: str, fecha: date) -> ValorCuota | None:
    """El valor cuota de ese día, solo si ya se publicó."""
    if not publicado(fecha):
        return None
    return ValorCuota.objects.filter(fondo_id=fondo, fecha=fecha).first()


def ultimo(fondo: str) -> ValorCuota | None:
    """El último valor cuota publicado (el precio de referencia para simular)."""
    v = ValorCuota.objects.filter(fondo_id=fondo).order_by("-fecha").first()
    while v is not None and not publicado(v.fecha):
        v = ValorCuota.objects.filter(fondo_id=fondo, fecha__lt=v.fecha).order_by("-fecha").first()
    return v


# ---------- Variación del día ----------
def _vcp(categoria: str, dia: date, en_dolares: bool) -> dict[str, float]:
    def cargar():
        filas = obtener_json(f"{BASE}/finanzas/fci/{categoria}/{dia:%Y/%m/%d}") or []
        return {f["fondo"]: float(f["vcp"]) for f in filas
                if f.get("vcp") and not f["fondo"].startswith("Moneda:") and bool(USD.search(f["fondo"])) == en_dolares}
    datos, _ = con_cache(f"fci:{categoria}:{dia}:{en_dolares}", 24 * 3600, cargar, ttl_respaldo=30 * 24 * 3600)
    return datos or {}


def _mep(dia: date) -> float | None:
    def cargar():
        r = obtener_json(f"{BASE}/cotizaciones/dolares/bolsa/{dia:%Y/%m/%d}")
        return float(r["venta"]) if r and r.get("venta") else None
    v, _ = con_cache(f"mep:{dia}", 24 * 3600, cargar, ttl_respaldo=30 * 24 * 3600)
    return v


def _con_datos(endpoint: str, dia: date, en_dolares: bool) -> tuple[date, dict[str, float]] | None:
    """El día pedido o el anterior más cercano (hasta 6 días) con datos de suficientes fondos: ArgentinaDatos
    publica con atraso y algunos días vienen casi vacíos."""
    for atras in range(7):
        d = dia - timedelta(days=atras)
        vcp = _vcp(endpoint, d, en_dolares)
        if len(vcp) >= MIN_FONDOS:
            return d, vcp
    return None


def variacion_real(categoria: str, dia: date, previo: date) -> float | None:
    """Mediana de la variación de los fondos reales de la categoría entre dos fechas (o None si no hay datos nuevos)."""
    endpoint, en_dolares = CATEGORIAS[categoria]
    try:
        hoy, antes = _con_datos(endpoint, dia, en_dolares), _con_datos(endpoint, previo, en_dolares)
        if hoy is None or antes is None or hoy[0] <= antes[0]:
            return None
        mep = None if en_dolares else (_mep(hoy[0]), _mep(antes[0]))
    except ServicioNoDisponible as e:
        log.info("ArgentinaDatos no disponible (%s): uso el modelo", e)
        return None
    (_, a), (_, b) = hoy, antes
    variaciones = [v for v in (a[f] / b[f] - 1 for f in a if b.get(f)) if v != 0 and abs(v) < 0.5]
    if len(variaciones) < MIN_FONDOS:
        return None
    if mep is not None:
        if not all(mep):
            return None
        variaciones = [(1 + v) / (mep[0] / mep[1]) - 1 for v in variaciones]
    return statistics.median(variaciones)


def variacion_modelo(categoria: str, fondo: str, dia: date) -> float:
    media, sigma = MODELO[categoria]
    rng = random.Random(f"valor-cuota-{fondo}-{dia.isoformat()}")
    return math.expm1(math.log1p(media) / DIAS_HABILES_MES + rng.gauss(0, sigma))


def publicar(fecha: date, fondos=None) -> list[ValorCuota]:
    """Publica el valor cuota de `fecha` (día hábil ya cerrado) para cada fondo que no lo tenga. Idempotente."""
    if not habil(fecha) or not publicado(fecha):
        return []
    nuevos = []
    for f in fondos or Fondo.objects.filter(activo=True):
        if ValorCuota.objects.filter(fondo=f, fecha=fecha).exists():
            continue
        anterior = ValorCuota.objects.filter(fondo=f, fecha__lt=fecha).order_by("-fecha").first()
        if anterior is None:
            base, var, fuente = Decimal("1"), 0.0, "modelo"
        else:
            base = anterior.valor
            var = variacion_real(f.categoria_referencia, fecha, anterior.fecha)
            fuente = "argentinadatos" if var is not None else "modelo"
            if var is None:
                var = variacion_modelo(f.categoria_referencia, f.codigo, fecha)
        nuevo = (base * Decimal(str(1 + var))).quantize(Decimal("0.000001"))
        with connection.cursor() as cur:
            cur.execute("INSERT INTO mandale.valor_cuota (fondo, fecha, valor, fuente) VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT (fondo, fecha) DO NOTHING", [f.codigo, fecha, nuevo, fuente])
        nuevos.append(ValorCuota(fondo=f, fecha=fecha, valor=nuevo, fuente=fuente))
    return nuevos


def publicar_hasta(hasta: date | None = None) -> int:
    """Completa los días hábiles que faltan desde el último publicado hasta `hasta` (por defecto, el último cerrado)."""
    hasta = min(hasta or ultimo_dia_publicable(), ultimo_dia_publicable())
    ultimo_dia = ValorCuota.objects.order_by("-fecha").values_list("fecha", flat=True).first()
    d = siguiente_habil(ultimo_dia) if ultimo_dia else hasta
    total = 0
    while d <= hasta:
        total += len(publicar(d))
        d = siguiente_habil(d)
    return total
