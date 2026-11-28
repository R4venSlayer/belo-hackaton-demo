"""Validadores deterministas de claves de pago por país.

Usan los algoritmos públicos de dígito verificador de cada sistema.
La IA nunca decide si una cuenta es válida: lo decide este módulo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Validacion:
    valida: bool
    tipo: str
    normalizada: str | None = None
    motivo: str | None = None
    error_verificador: bool = False  # falló el dígito verificador (posible typo)
    solo_estructura: bool = False  # el formato es correcto pero no hay verificador público
    extra: dict = field(default_factory=dict)


# Tipos de clave cuya validez se comprueba con un dígito verificador.
TIPOS_CON_VERIFICADOR = {"CBU", "CVU", "PIX_CPF", "PIX_CNPJ", "RUT"}

# Método del destinatario (destinatario.metodo) según el tipo de clave.
METODO_POR_TIPO = {
    "CBU": "cuenta_bancaria", "CVU": "billetera", "ALIAS": "billetera",
    "BO_CELULAR": "billetera", "BO_CUENTA": "cuenta_bancaria",
    "PIX_CPF": "cuenta_bancaria", "PIX_CNPJ": "cuenta_bancaria", "PIX_EMAIL": "cuenta_bancaria",
    "PIX_CELULAR": "cuenta_bancaria", "PIX_ALEATORIA": "cuenta_bancaria",
    "BREB_CELULAR": "billetera", "BREB_DOCUMENTO": "billetera", "BREB_CORREO": "billetera", "BREB_ALFANUMERICA": "billetera",
    "CCI": "cuenta_bancaria", "RUT": "cuenta_bancaria",
}


def solo_digitos(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def _ok(tipo, normalizada, **kw):
    return Validacion(True, tipo, normalizada, **kw)


def _mal(tipo, motivo, **kw):
    return Validacion(False, tipo, None, motivo, **kw)


def _suma(digitos: str, pesos: list[int]) -> int:
    return sum(int(d) * p for d, p in zip(digitos, pesos))


# ---------- Argentina: CBU / CVU ----------
def cbu_ok(v: str) -> bool:
    if not re.fullmatch(r"\d{22}", v):
        return False
    b1, b2 = v[:8], v[8:]
    d1 = (10 - _suma(b1, [7, 1, 3, 9, 7, 1, 3]) % 10) % 10
    d2 = (10 - _suma(b2, [3, 9, 7, 1, 3, 9, 7, 1, 3, 9, 7, 1, 3]) % 10) % 10
    return d1 == int(b1[7]) and d2 == int(b2[13])


def validar_cbu(raw) -> Validacion:
    v = solo_digitos(raw)
    tipo = "CVU" if v.startswith("000") else "CBU"
    if len(v) != 22:
        return _mal(tipo, f"Tiene {len(v)} dígitos y un {tipo} lleva 22.")
    if not cbu_ok(v):
        return _mal(tipo, "Los dígitos verificadores no coinciden: probablemente hay un número mal tipeado.", error_verificador=True)
    return _ok(tipo, v)


def validar_alias(raw) -> Validacion:
    v = str(raw or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9.-]{6,20}", v):
        return _mal("ALIAS", "Un alias lleva entre 6 y 20 caracteres: letras, números, punto o guion.")
    return _ok("ALIAS", v)


# ---------- Brasil: claves Pix ----------
def cpf_ok(v: str) -> bool:
    if not re.fullmatch(r"\d{11}", v) or len(set(v)) == 1:
        return False

    def dv(n):
        s = sum(int(v[i]) * (n + 1 - i) for i in range(n))
        r = (s * 10) % 11
        return 0 if r == 10 else r

    return dv(9) == int(v[9]) and dv(10) == int(v[10])


def cnpj_ok(v: str) -> bool:
    if not re.fullmatch(r"\d{14}", v) or len(set(v)) == 1:
        return False

    def dv(pesos):
        r = _suma(v, pesos) % 11
        return 0 if r < 2 else 11 - r

    return dv([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == int(v[12]) and dv([6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == int(v[13])


EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", re.I)


def validar_pix(raw) -> Validacion:
    s = str(raw or "").strip()
    if EMAIL_RE.match(s):
        return _ok("PIX_EMAIL", s.lower())
    if UUID_RE.match(s):
        return _ok("PIX_ALEATORIA", s.lower())
    if s.startswith("+"):
        d = solo_digitos(s)
        if not re.fullmatch(r"55\d{2}9\d{8}", d):
            return _mal("PIX_CELULAR", "Un celular Pix es +55, 2 dígitos de área y 9 dígitos que empiezan con 9.")
        return _ok("PIX_CELULAR", f"+{d}")
    d = solo_digitos(s)
    if len(d) == 11:
        return _ok("PIX_CPF", d) if cpf_ok(d) else _mal("PIX_CPF", "El CPF no pasa la verificación: revisa los dígitos.", error_verificador=True)
    if len(d) == 14:
        return _ok("PIX_CNPJ", d) if cnpj_ok(d) else _mal("PIX_CNPJ", "El CNPJ no pasa la verificación: revisa los dígitos.", error_verificador=True)
    return _mal("PIX", "No parece una clave Pix: usa CPF, CNPJ, e-mail, celular (+55…) o clave aleatoria.")


# ---------- Bolivia: billeteras (celular) y cuentas bancarias ----------
def validar_bolivia(raw) -> Validacion:
    """Billetera móvil: celular de 8 dígitos que empieza con 6 o 7 (con o sin +591), normalizado como 591XXXXXXXX.
    Cuenta bancaria: 10 a 15 dígitos; no hay verificador público uniforme, se valida la estructura."""
    d = solo_digitos(raw)
    if re.fullmatch(r"(591)?[67]\d{7}", d):
        return _ok("BO_CELULAR", "591" + d[-8:])
    if re.fullmatch(r"\d{10,15}", d):
        return _ok("BO_CUENTA", d, solo_estructura=True)
    return _mal("BO", "No parece un dato de Bolivia: usa el celular de la billetera (8 dígitos, empieza con 6 o 7) o el número de cuenta bancaria.")


# ---------- Colombia: llaves Bre-B ----------
def validar_breb(raw) -> Validacion:
    s = str(raw or "").strip()
    if s.startswith("@"):
        if not re.fullmatch(r"@[a-zA-Z0-9]{3,20}", s):
            return _mal("BREB_ALFANUMERICA", "Una llave alfanumérica empieza con @ y lleva de 3 a 20 letras o números.")
        return _ok("BREB_ALFANUMERICA", s.lower())
    if EMAIL_RE.match(s):
        return _ok("BREB_CORREO", s.lower())
    d = solo_digitos(s)
    if re.fullmatch(r"3\d{9}", d) or re.fullmatch(r"573\d{9}", d):
        return _ok("BREB_CELULAR", d[-10:])
    if re.fullmatch(r"\d{6,10}", d):
        return _ok("BREB_DOCUMENTO", d)
    return _mal("BREB", "No parece una llave Bre-B: usa celular (3xx…), cédula, correo o una llave que empiece con @.")


# ---------- Perú: CCI ----------
def validar_cci(raw) -> Validacion:
    v = solo_digitos(raw)
    if len(v) != 20:
        return _mal("CCI", f"Tiene {len(v)} dígitos y un CCI lleva 20.")
    return _ok("CCI", v, solo_estructura=True)


# ---------- Chile: RUT ----------
def rut_dv(cuerpo: str) -> str:
    s, mul = 0, 2
    for d in reversed(cuerpo):
        s += int(d) * mul
        mul = 2 if mul == 7 else mul + 1
    r = 11 - s % 11
    return "0" if r == 11 else "K" if r == 10 else str(r)


def validar_rut(raw) -> Validacion:
    s = re.sub(r"[^0-9K]", "", str(raw or "").upper())
    if not (8 <= len(s) <= 9) or not re.fullmatch(r"\d+[0-9K]", s):
        return _mal("RUT", "Un RUT tiene 7 u 8 dígitos y un verificador (0-9 o K).")
    cuerpo, dv = s[:-1], s[-1]
    if rut_dv(cuerpo) != dv:
        return _mal("RUT", "El dígito verificador del RUT no coincide: revisa los números.", error_verificador=True)
    return _ok("RUT", f"{cuerpo}-{dv}")


def validar_clave(pais: str, raw) -> Validacion:
    """Valida una clave según el país destino (países de docs/modelo_datos.md: AR, BO, BR, CL, CO, PE)."""
    s = str(raw or "").strip()
    if not s:
        return _mal("VACIA", "Falta el dato de la cuenta de destino.")
    if pais == "AR":
        d = solo_digitos(s)
        if re.fullmatch(r"[\d\s-]+", s) or len(d) >= 20:
            return validar_cbu(s)
        return validar_alias(s)
    validadores = {"BO": validar_bolivia, "BR": validar_pix, "CO": validar_breb, "PE": validar_cci, "CL": validar_rut}
    if pais in validadores:
        return validadores[pais](s)
    return _mal("PAIS", "Ese país todavía no está disponible.")


def verificador_para(tipo: str):
    """(longitud, función) del verificador para buscar typos, o None."""
    return {
        "CBU": (22, cbu_ok), "CVU": (22, cbu_ok),
        "PIX_CPF": (11, cpf_ok), "PIX_CNPJ": (14, cnpj_ok),
    }.get(tipo)


def candidatos_typo(digitos: str, verifica) -> list[str]:
    """Candidatos con UN error típico corregido (un dígito cambiado o dos vecinos invertidos) que pasan el verificador."""
    out: list[str] = []
    vistos = set()

    def agregar(c):
        if c not in vistos and verifica(c):
            vistos.add(c)
            out.append(c)

    a = list(digitos)
    for i in range(len(a) - 1):
        if a[i] != a[i + 1]:
            c = a.copy()
            c[i], c[i + 1] = c[i + 1], c[i]
            agregar("".join(c))
    for i in range(len(a)):
        for d in "0123456789":
            if d != a[i]:
                c = a.copy()
                c[i] = d
                agregar("".join(c))
    return out
