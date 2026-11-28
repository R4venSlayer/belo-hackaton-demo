"""Cliente de Gemini (google-genai) con salida JSON según esquema.

Lo que la IA NO hace: validar cuentas, calcular cifras, cotizar ni mover plata (bot/PLAN.md: "El LLM no calcula
cifras"). Si no hay GEMINI_API_KEY o la llamada falla, devuelve None y el servicio usa el respaldo local.
"""
from __future__ import annotations

import json
import logging
from decimal import Decimal

from django.conf import settings

log = logging.getLogger(__name__)

_cliente = None


def habilitada() -> bool:
    return bool(settings.GEMINI_API_KEY)


def _cliente_gemini():
    global _cliente
    if _cliente is None:
        from google import genai
        from google.genai import types

        _cliente = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=int(settings.GEMINI_TIMEOUT * 1000)),
        )
    return _cliente


def nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


# Códigos con los que vale la pena probar el siguiente modelo: modelo retirado, cuota o demanda alta.
CODIGOS_REINTENTABLES = {404, 429, 500, 503}


def modelos() -> list[str]:
    """GEMINI_MODEL y, en orden, GEMINI_MODELOS_RESPALDO (sin repetir)."""
    lista = [settings.GEMINI_MODEL] + [m.strip() for m in settings.GEMINI_MODELOS_RESPALDO.split(",")]
    return list(dict.fromkeys(m for m in lista if m))


def generar_json(instrucciones: str, contenido: str, esquema: dict, max_tokens: int = 1024) -> dict | None:
    """Llama a Gemini y devuelve el JSON parseado, o None ante cualquier problema (sin clave, red, bloqueo, JSON inválido).

    Si un modelo está retirado, sin cuota o saturado, prueba el siguiente de la lista.
    """
    if not habilitada():
        return None
    from google.genai import errors, types

    config = types.GenerateContentConfig(
        system_instruction=instrucciones,
        response_mime_type="application/json",
        response_json_schema=esquema,
        temperature=0.1,
        max_output_tokens=max_tokens,
    )
    for modelo in modelos():
        try:
            r = _cliente_gemini().models.generate_content(model=modelo, contents=contenido, config=config)
            texto = r.text
            if not texto:
                motivo = getattr(r.candidates[0], "finish_reason", None) if r.candidates else getattr(r, "prompt_feedback", None)
                log.warning("Gemini (%s) no devolvió texto (%s); uso el respaldo local.", modelo, motivo)
                return None
            datos = json.loads(texto, parse_float=Decimal)
            return datos if isinstance(datos, dict) else None
        except errors.APIError as e:
            codigo = getattr(e, "code", None)
            log.warning("Gemini (%s) respondió %s.", modelo, codigo)
            if codigo in CODIGOS_REINTENTABLES:
                continue
            return None
        except (ValueError, TypeError, AttributeError, IndexError) as e:
            log.warning("Respuesta de Gemini (%s) inválida (%s); uso el respaldo local.", modelo, type(e).__name__)
            return None
        except Exception as e:  # errores de red del SDK (httpx) u otros: nunca romper la app por la IA
            log.warning("Gemini (%s) falló (%s); uso el respaldo local.", modelo, type(e).__name__)
            return None
    log.warning("Ningún modelo de Gemini respondió; uso el respaldo local.")
    return None
