"""Lee db/consultas/consultas.sql y devuelve las consultas por nombre.

    from consultas import cargar
    sql = cargar()["resumen_mes"]
    conn.execute(sql, {"usuario_id": ..., "mes": "2026-11-01"})

Cada bloque empieza con una línea "-- name: <nombre>". Los comentarios dentro del bloque se conservan.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parent.parent / "consultas" / "consultas.sql"
PATRON = re.compile(r"^--\s*name:\s*(\w+)\s*$", re.MULTILINE)


@lru_cache(maxsize=None)
def cargar(archivo: Path = ARCHIVO) -> dict[str, str]:
    texto = archivo.read_text(encoding="utf-8")
    marcas = list(PATRON.finditer(texto))
    consultas = {}
    for i, m in enumerate(marcas):
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)
        nombre = m.group(1)
        if nombre in consultas:
            raise ValueError(f"consulta repetida en {archivo.name}: {nombre}")
        consultas[nombre] = texto[m.end():fin].strip().rstrip(";")
    return consultas
