"""Cliente de Gemini (google-genai) con salida JSON según esquema.

Lo que la IA NO hace: validar cuentas, calcular cifras, cotizar ni mover plata (bot/PLAN.md: "El LLM no calcula
cifras"). Si no hay GEMINI_API_KEY o la llamada falla, devuelve None y el servicio usa el respaldo local.
"""
from __future__ import annotations

import json
import logging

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


def generar_json(instrucciones: str, contenido: str, esquema: dict, max_tokens: int = 1024) -> dict | None:
    """Llama a Gemini y devuelve el JSON parseado, o None ante cualquier problema (sin clave, red, bloqueo, JSON inválido)."""
    if not habilitada():
        return None
    try:
        from google.genai import errors, types

        config = {
            "system_instruction": instrucciones,
            "response_mime_type": "application/json",
            "response_json_schema": esquema,
            "temperature": 0.1,
            "max_output_tokens": max_tokens,
        }
        if "flash" in settings.GEMINI_MODEL:
            config["thinking_config"] = types.ThinkingConfig(thinking_budget=0)  # respuestas rápidas
        r = _cliente_gemini().models.generate_content(
            model=settings.GEMINI_MODEL, contents=contenido, config=types.GenerateContentConfig(**config),
        )
        texto = r.text
        if not texto:
            motivo = getattr(r.candidates[0], "finish_reason", None) if r.candidates else getattr(r, "prompt_feedback", None)
            log.warning("Gemini no devolvió texto (%s); uso el respaldo local.", motivo)
            return None
        datos = json.loads(texto)
        return datos if isinstance(datos, dict) else None
    except errors.APIError as e:
        log.warning("Gemini no disponible (%s %s); uso el respaldo local.", getattr(e, "code", ""), type(e).__name__)
    except (ValueError, TypeError, AttributeError, IndexError) as e:
        log.warning("Respuesta de Gemini inválida (%s); uso el respaldo local.", type(e).__name__)
    except Exception as e:  # errores de red del SDK (httpx) u otros: nunca romper la app por la IA
        log.warning("Gemini falló (%s); uso el respaldo local.", type(e).__name__)
    return None
