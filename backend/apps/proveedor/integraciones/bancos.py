"""Identificación del banco de destino y del titular de claves de empresas.

- CBU (Argentina) y CLABE (México) llevan el código del banco en sus primeros 3 dígitos (catálogos BCRA y Banxico).
- CNPJ (Brasil) es un registro público de empresas: BrasilAPI devuelve la razón social para confirmar el titular.
"""
from __future__ import annotations

from .http import ServicioNoDisponible, con_cache, obtener_json

# Catálogo parcial de entidades por código (BCRA). CVU (código 000) corresponde a billeteras virtuales.
BANCOS_AR = {
    "007": "Banco de Galicia", "011": "Banco de la Nación Argentina", "014": "Banco de la Provincia de Buenos Aires",
    "015": "ICBC Argentina", "017": "BBVA Argentina", "027": "Banco Supervielle", "034": "Banco Patagonia",
    "044": "Banco Hipotecario", "072": "Banco Santander Argentina", "150": "HSBC Argentina", "191": "Banco Credicoop",
    "285": "Banco Macro", "299": "Banco Comafi",
}

# Catálogo parcial de participantes SPEI por código (Banxico).
BANCOS_MX = {
    "002": "Banamex", "012": "BBVA México", "014": "Santander México", "021": "HSBC México", "030": "BanBajío",
    "036": "Inbursa", "044": "Scotiabank México", "058": "Banregio", "072": "Banorte", "127": "Banco Azteca",
    "137": "BanCoppel", "646": "STP",
}


def banco_por_clave(pais: str, tipo: str, clave: str) -> str | None:
    if tipo == "CVU":
        return "Billetera virtual (CVU)"
    if tipo == "CBU":
        return BANCOS_AR.get(clave[:3])
    if tipo == "CLABE":
        return BANCOS_MX.get(clave[:3])
    return None


def empresa_por_cnpj(cnpj: str) -> tuple[dict | None, bool]:
    """Razón social y situación de una empresa brasileña. None si el CNPJ no existe."""

    def cargar():
        d = obtener_json(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}")
        if d is None:
            return None
        if not d.get("razao_social"):
            raise ServicioNoDisponible("brasilapi.com.br: respuesta inválida")
        return {"razao_social": d["razao_social"], "situacion": d.get("descricao_situacao_cadastral") or "", "uf": d.get("uf") or ""}

    return con_cache(f"cnpj:{cnpj}", 24 * 3600, cargar)
