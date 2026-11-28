"""Países y redes de pago soportados."""

PAISES = {
    "AR": {"nombre": "Argentina", "moneda": "ARS", "red": "Transferencias 3.0", "pista": "CBU, CVU o alias", "eta_segundos": 10, "decimales": 2, "zona": "America/Argentina/Buenos_Aires"},
    "BR": {"nombre": "Brasil", "moneda": "BRL", "red": "Pix", "pista": "clave Pix (CPF, CNPJ, e-mail, celular o aleatoria)", "eta_segundos": 10, "decimales": 2, "zona": "America/Sao_Paulo"},
    "MX": {"nombre": "México", "moneda": "MXN", "red": "SPEI", "pista": "CLABE de 18 dígitos", "eta_segundos": 30, "decimales": 2, "zona": "America/Mexico_City"},
    "CO": {"nombre": "Colombia", "moneda": "COP", "red": "Bre-B", "pista": "llave Bre-B (celular, cédula, correo o @llave)", "eta_segundos": 20, "decimales": 0, "zona": "America/Bogota"},
    "PE": {"nombre": "Perú", "moneda": "PEN", "red": "Transferencia interbancaria inmediata", "pista": "CCI de 20 dígitos", "eta_segundos": 60, "decimales": 2, "zona": "America/Lima"},
    "CL": {"nombre": "Chile", "moneda": "CLP", "red": "Transferencia electrónica", "pista": "RUT del destinatario", "eta_segundos": 60, "decimales": 0, "zona": "America/Santiago"},
}

MONEDAS_LOCALES = {p["moneda"] for p in PAISES.values()}
MONEDAS = {"USD", *MONEDAS_LOCALES}
