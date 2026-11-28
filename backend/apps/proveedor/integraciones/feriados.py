"""Feriados nacionales (Nager.Date) para calcular días hábiles de la transferencia bancaria tradicional."""
from __future__ import annotations

from datetime import date, timedelta

from .http import ServicioNoDisponible, con_cache, obtener_json


def feriados(pais: str, anio: int) -> set[date]:
    def cargar():
        d = obtener_json(f"https://date.nager.at/api/v3/PublicHolidays/{anio}/{pais}")
        if not isinstance(d, list):
            raise ServicioNoDisponible("date.nager.at: respuesta inválida")
        return [x["date"] for x in d if x.get("global", True)]

    try:
        lista, _ = con_cache(f"feriados:{pais}:{anio}", 24 * 3600, cargar, ttl_respaldo=400 * 24 * 3600)
    except ServicioNoDisponible:
        return set()  # sin datos: solo se saltan fines de semana
    return {date.fromisoformat(x) for x in lista or []}


def es_habil(pais: str, d: date) -> bool:
    return d.weekday() < 5 and d not in feriados(pais, d.year)


def sumar_dias_habiles(pais: str, desde: date, dias: int) -> date:
    d = desde
    while dias > 0:
        d += timedelta(days=1)
        if es_habil(pais, d):
            dias -= 1
    return d
