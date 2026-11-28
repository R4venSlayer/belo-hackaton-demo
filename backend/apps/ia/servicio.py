"""Interpretación de pedidos: OpenAI cuando está disponible (fase 3), parser local siempre como respaldo."""
from __future__ import annotations

from . import parser_local


def interpretar(texto: str, mensaje: str = "") -> dict:
    """Devuelve {"datos": {...}, "senal": {...} | None, "respuesta": str | None, "fuente": "openai" | "local"}."""
    return {"datos": parser_local.interpretar(texto), "senal": None, "respuesta": None, "fuente": "local"}
