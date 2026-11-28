"""Interpretación de pedidos: OpenAI cuando está disponible, parser local siempre como respaldo y complemento."""
from __future__ import annotations

from . import openai_cliente, parser_local

CAMPOS = ("monto", "moneda", "pais", "nombre", "clave", "proposito")


def interpretar(texto: str, mensaje: str = "") -> dict:
    """Devuelve {"datos": {...}, "senal": {...} | None, "respuesta": str | None, "fuente": "openai" | "local"}."""
    local = parser_local.interpretar(texto)
    ia = openai_cliente.interpretar(texto, mensaje)
    if ia is None:
        return {"datos": local, "senal": None, "respuesta": None, "fuente": "local"}

    datos = {k: ia["datos"][k] if ia["datos"][k] is not None else local[k] for k in CAMPOS}
    # Monto y moneda van juntos. Si la IA leyó el monto pero no pudo ubicar la moneda, es ambiguo:
    # se deja vacía para preguntar (el parser local asumiría USD, que puede ser un error grave).
    if ia["datos"]["monto"] is not None:
        datos["moneda"] = ia["datos"]["moneda"]
    else:
        datos["moneda"] = local["moneda"]
    return {"datos": datos, "senal": ia["senal"], "respuesta": ia["respuesta"], "fuente": "openai"}
