"""Parser sin IA: entiende pedidos simples en español. Respaldo cuando no hay clave de Gemini o la llamada falla."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from apps.envios.dominio.destinatario import sin_tildes
from apps.envios.dominio.paises import PAISES

PALABRAS_PAIS = [
    ("CO", ["colombia", "bogota", "medellin", "cali", "barranquilla", "cartagena", "bre-b", "breb", "nequi", "cop"]),
    ("BR", ["brasil", "brazil", "sao paulo", "rio de janeiro", "florianopolis", "pix", "reales", "reais", "brl"]),
    ("BO", ["bolivia", "la paz", "el alto", "santa cruz", "cochabamba", "sucre", "oruro", "potosi", "tarija", "bolivianos", "bob"]),
    ("PE", ["peru", "lima", "arequipa", "cusco", "cci", "soles", "pen"]),
    ("CL", ["chile", "santiago", "valparaiso", "rut", "clp"]),
    ("AR", ["argentina", "buenos aires", "cordoba", "rosario", "mendoza", "cvu", "cbu", "alias", "ars"]),
]


def detectar_pais(texto: str) -> str | None:
    t = f" {sin_tildes(texto)} "
    for codigo, palabras in PALABRAS_PAIS:
        if any(re.search(rf"[^a-z]{re.escape(w)}[^a-z]", t) for w in palabras):
            return codigo
    return None


def parsear_numero(raw: str) -> Decimal | None:
    """'1.500' → 1500, '1,5' → 1.5, '200.000' → 200000, '1.234,56' → 1234.56, '50.5' → 50.5"""
    s = raw.strip()
    if "." in s and "," in s:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        mil = "," if dec == "." else "."
        s = s.replace(mil, "").replace(dec, ".")
    elif "." in s or "," in s:
        sep = "." if "." in s else ","
        partes = s.split(sep)
        miles = len(partes) > 1 and all(len(p) == 3 for p in partes[1:])
        s = "".join(partes) if miles else ".".join(partes)
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


MONEDAS = [
    ("USD", {"usd", "dolares", "dolar", "u$s", "us$", "usdc", "usdt", "dolares digitales", "verdes"}),
    ("BRL", {"reales", "reais", "brl", "r$"}),
    ("BOB", {"bob", "bolivianos", "boliviano"}),
    ("COP", {"cop"}),
    ("PEN", {"soles", "pen", "s/"}),
    ("CLP", {"clp"}),
    ("ARS", {"ars"}),
    ("PESOS", {"pesos", "lucas", "luca"}),
]

CLAVES = [
    re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b", re.I),
    re.compile(r"[^\s@]+@[^\s@]+\.[a-z]{2,}", re.I),
    re.compile(r"@[a-z0-9]{3,20}\b", re.I),
    re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b"),
    re.compile(r"\+\d[\d\s-]{9,16}\d"),
]
NUMERO_LARGO = re.compile(r"\b\d[\d\s.-]{6,30}\d\b")  # desde 8 dígitos: celulares de Bolivia

MONTO = re.compile(
    r"(?:(us\$|u\$s|r\$|s/|\$)\s*)?(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(mil|k|lucas|luca)?\s*"
    r"(dolares digitales|dolares|dolar|usdc|usdt|usd|u\$s|us\$|verdes|reales|reais|brl|bolivianos|boliviano|bob|pesos|cop|soles|pen|clp|ars)?"
)

NOMBRE = re.compile(r"\b(?:a|para|pra|pro)\s+((?:[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+)(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){0,3})")
VINCULO = re.compile(r"\b(?:a|para)\s+(mi\s+(?:mama|mami|madre|papa|padre|hijo|hija|hermano|hermana|abuela|abuelo|tia|tio|amigo|amiga|novio|novia|esposo|esposa))\b")
PROPOSITO = re.compile(r"\bpara (?:el |la |los |las |su |sus )?(alquiler|renta|arriendo|remedios|medicamentos|colegio|escuela|universidad|comida|mercado|cumpleanos|regalo|deuda|factura|cuenta de luz|tratamiento)\b")


def _extraer_clave(texto: str) -> str | None:
    for r in CLAVES:
        m = r.search(texto)
        if m:
            return m.group(0).strip()
    for m in NUMERO_LARGO.finditer(texto):
        v = m.group(0).strip()
        if len(re.sub(r"\D", "", v)) >= 8:
            return v
    return None


def _extraer_nombre(texto: str) -> str | None:
    m = NOMBRE.search(texto)
    if m and not detectar_pais(m.group(1)):
        return m.group(1)
    rel = VINCULO.search(sin_tildes(texto))
    if not rel:
        return None
    original = re.search(r"\bmi\s+[a-záéíóúñü]+", texto, re.I)
    return original.group(0).lower() if original and sin_tildes(original.group(0)) == rel.group(1) else rel.group(1)


def interpretar(texto: str, *, asumir_usd: bool = True) -> dict:
    clave = _extraer_clave(texto)
    sin_clave = texto.replace(clave, " ") if clave else texto
    t = sin_tildes(sin_clave)

    monto, palabra_moneda = None, None
    m = MONTO.search(t)
    if m:
        monto = parsear_numero(m.group(2))
        if monto is not None and m.group(3):
            monto *= 1000
        simbolo = m.group(1)
        por_simbolo = {"us$": "usd", "u$s": "usd", "r$": "reais", "s/": "soles", "$": "pesos"}
        palabra_moneda = m.group(4) or (por_simbolo.get(simbolo) if simbolo else None)

    pais = detectar_pais(texto)
    moneda = None
    if palabra_moneda:
        moneda = next((c for c, ws in MONEDAS if palabra_moneda in ws), None)
    if moneda == "PESOS":
        moneda = PAISES[pais]["moneda"] if pais in ("AR", "CO", "CL") else None
    # Sin moneda explícita asumimos dólares (el saldo está en dólares digitales).
    # Si dijo "pesos" y no sabemos el país, la dejamos vacía para preguntar en vez de adivinar.
    if asumir_usd and monto is not None and not moneda and not palabra_moneda:
        moneda = "USD"

    prop = PROPOSITO.search(sin_tildes(texto))
    return {
        "monto": round(monto, 2) if monto and monto > 0 else None,
        "moneda": moneda,
        "pais": pais,
        "nombre": _extraer_nombre(texto),
        "clave": clave,
        "proposito": prop.group(1) if prop else None,
    }
