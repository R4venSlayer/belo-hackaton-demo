"""Identificación del banco de destino y del titular de claves de empresas.

- CBU (Argentina) lleva el código del banco en sus primeros 3 dígitos (catálogo BCRA).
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


def banco_por_clave(pais: str, tipo: str, clave: str) -> str | None:
    if tipo == "CVU":
        return "Billetera virtual (CVU)"
    if tipo == "CBU":
        return BANCOS_AR.get(clave[:3])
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
