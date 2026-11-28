"""Consultas con nombre de db/consultas/consultas.sql (misma fuente que usan las pruebas de la base)."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.db import connection


def _archivo() -> Path:
    for base in (Path(settings.BASE_DIR) / "db", Path(settings.BASE_DIR).parent / "db"):
        f = base / "consultas" / "consultas.sql"
        if f.exists():
            return f
    raise FileNotFoundError("No se encontró db/consultas/consultas.sql")


@lru_cache(maxsize=1)
def consultas() -> dict[str, str]:
    texto = _archivo().read_text(encoding="utf-8")
    partes = re.split(r"^-- name: (\w+)\s*$", texto, flags=re.M)
    return {partes[i]: partes[i + 1].strip().rstrip(";") for i in range(1, len(partes), 2)}


def ejecutar(nombre: str, **params) -> list[dict]:
    with connection.cursor() as cur:
        cur.execute(consultas()[nombre], params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, fila)) for fila in cur.fetchall()]


def una(nombre: str, **params) -> dict | None:
    filas = ejecutar(nombre, **params)
    return filas[0] if filas else None
