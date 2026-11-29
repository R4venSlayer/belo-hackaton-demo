#!/usr/bin/env python3
"""
Generador de datos sintéticos de Mándale (v2).

Exporta un CSV por tabla del modelo de datos (docs/modelo_datos.md), listos para
db/herramientas/cargar_csv.py:

  pais, moneda, categoria, comercio, tasa_cambio, usuario, cuenta, dispositivo,
  destinatario, operacion, asiento, reporte_fraude

Modos:
  semilla   -> solo Valeria (usuaria de la demo), con las cifras exactas de los mockups
  completo  -> Valeria + N usuarios sintéticos con historial y episodios de estafa
  ambos     -> genera las dos carpetas

Uso:
  pip install -r requirements.txt   (solo librería estándar; no requiere nada extra)
  python ml/generar_datos.py --modo ambos --usuarios 300 --semilla 42 --salida ml/data

Convenciones (ver docs/modelo_datos.md, secciones 3.7 y 6):
  - Montos con 6 decimales como texto (Decimal), nunca float.
  - Fechas ISO 8601 en UTC con sufijo Z.
  - Vacío = NULL.
  - tasa_cambio.csv y asiento.csv no traen 'id' (lo genera la base).
  - asiento.csv no trae 'saldo_resultante' (lo calcula el trigger) y viene en orden cronológico.
  - En operacion.csv las operaciones padre aparecen antes que sus hijas.
  - Las cuentas se exportan con saldo 0: el saldo lo acumulan los triggers al cargar los asientos.
  - usuario.csv trae el correo (dominios .test reservados), pero NUNCA contraseñas: el usuario de
    Django de Valeria lo crea `cargar_semilla` con DEMO_PASSWORD.

TODOS LOS DATOS SON INVENTADOS. No hay personas ni cuentas reales.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import random
import sys
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import personas_credito

D = Decimal
Q6 = D("0.000001")
UTC = timezone.utc

# ---------------------------------------------------------------------------
# Datos de referencia (deben coincidir con db/sql/080_datos_referencia.sql)
# ---------------------------------------------------------------------------

MONEDAS = [  # codigo, nombre, decimales, es_digital
    ("USD", "Dólar estadounidense", 2, False),
    ("USDT", "Tether (dólar digital)", 6, True),
    ("ARS", "Peso argentino", 2, False),
    ("BOB", "Boliviano", 2, False),
    ("BRL", "Real brasileño", 2, False),
    ("CLP", "Peso chileno", 0, False),
    ("COP", "Peso colombiano", 0, False),
    ("PEN", "Sol peruano", 2, False),
]

PAISES = [  # codigo, nombre, moneda_local
    ("AR", "Argentina", "ARS"),
    ("BO", "Bolivia", "BOB"),
    ("BR", "Brasil", "BRL"),
    ("CL", "Chile", "CLP"),
    ("CO", "Colombia", "COP"),
    ("PE", "Perú", "PEN"),
]

CATEGORIAS = [
    ("envios", "Envíos"),
    ("arriendo", "Arriendo"),
    ("servicios", "Servicios"),
    ("compras", "Compras"),
    ("suscripciones", "Suscripciones"),
    ("ingresos", "Ingresos"),
    ("conversiones", "Conversiones"),
    ("credito", "Crédito"),
    ("inversiones", "Inversiones"),
]

# Tasas SIMULADAS (unidades por 1 USD). ARS se mueve en el tiempo; el resto es fijo.
TASA_FIJA = {"USD": D("1"), "USDT": D("1"), "BOB": D("6.96"), "BRL": D("5.50"),
             "CLP": D("950"), "COP": D("4000"), "PEN": D("3.70")}
# Puntos de anclaje de ARS; entre ellos se interpola linealmente (diario).
ANCLAS_ARS = [(datetime(2025, 12, 1, tzinfo=UTC), D("950")),
              (datetime(2026, 3, 1, tzinfo=UTC), D("990")),
              (datetime(2026, 10, 31, tzinfo=UTC), D("1210")),
              (datetime(2026, 11, 30, tzinfo=UTC), D("1400"))]
INICIO_TASAS = datetime(2025, 12, 1, tzinfo=UTC)
FIN_TASAS = datetime(2026, 11, 30, tzinfo=UTC)

# Comercios (nombre, categoria, pais, es_suscripcion)
COMERCIOS = [
    ("Arriendo apartamento", "arriendo", "AR", False),
    ("Internet hogar", "servicios", "AR", False),
    ("Luz", "servicios", "AR", False),
    ("Plan celular", "servicios", "AR", False),
    ("Música streaming", "suscripciones", None, True),
    ("Video streaming", "suscripciones", None, True),
    ("Almacenamiento en la nube", "suscripciones", None, True),
    ("Supermercado", "compras", "AR", False),
    ("Tienda en línea", "compras", None, False),
    ("Farmacia", "compras", "AR", False),
]

TIPOS_ESTAFA = ["falso_familiar", "falso_reclutador", "inversion_falsa",
                "cuenta_tomada", "falso_vendedor", "falso_soporte"]

COLUMNAS = {
    "pais": ["codigo", "nombre", "moneda_local", "activo"],
    "moneda": ["codigo", "nombre", "decimales", "es_digital"],
    "categoria": ["codigo", "nombre"],
    "comercio": ["id", "nombre", "categoria", "pais", "es_suscripcion"],
    "tasa_cambio": ["moneda", "unidades_por_usd", "vigente_desde", "fuente"],
    "usuario": ["id", "email", "nombre", "pais_residencia", "segmento", "fecha_registro", "estado"],
    "cuenta": ["id", "usuario_id", "moneda", "tipo", "saldo", "version"],
    "dispositivo": ["id", "usuario_id", "huella_hash", "etiqueta", "primer_uso",
                    "ultimo_uso", "confiable"],
    "destinatario": ["id", "usuario_id", "nombre", "pais", "moneda", "relacion", "metodo",
                     "identificador_enmascarado", "identificador_hash", "fecha_alta", "estado"],
    "operacion": ["id", "usuario_id", "tipo", "estado", "monto_origen", "moneda_origen",
                  "monto_destino", "moneda_destino", "monto_usd", "tasa_aplicada",
                  "comision_usd", "ruta", "destinatario_id", "comercio_id", "categoria",
                  "descripcion", "mensaje", "dispositivo_id", "operacion_padre_id",
                  "disponible_desde", "clave_idempotencia", "fecha", "completada_en"],
    "asiento": ["operacion_id", "cuenta_id", "monto", "creado_en"],
    "reporte_fraude": ["id", "operacion_id", "origen", "tipo_estafa", "confirmado", "creado_en"],
    # Crédito e inversiones (docs/modelo_datos.md §3.8 y §3.9)
    "perfil_financiero": ["usuario_id", "categoria_asesor", "ingreso_mensual_verificado", "moneda_ingreso",
                          "fuente_ingreso", "obligaciones_mensuales", "perfil_inversor", "verificado_por",
                          "verificado_en", "vigente_hasta"],
    "valor_cuota": ["fondo", "fecha", "valor", "fuente"],
    "evaluacion_credito": ["id", "usuario_id", "puntaje", "categoria", "factores", "moneda", "ingreso_considerado",
                           "cuota_maxima", "limite", "producto", "version_reglas", "creada_en"],
    "oferta_credito": ["id", "evaluacion_id", "usuario_id", "producto", "moneda", "monto", "plazo_meses", "tna",
                       "tea", "cft", "cuota", "total_a_pagar", "otorgamiento", "impuestos", "monto_neto",
                       "cronograma", "estado", "vence_en", "clave_idempotencia", "creada_en"],
    "credito": ["id", "usuario_id", "oferta_id", "producto", "moneda", "monto", "plazo_meses", "tna", "tea", "cft",
                "cuota", "saldo_capital", "estado", "operacion_desembolso_id", "cuenta_garantia_id",
                "monto_garantia", "debito_automatico", "otorgado_en", "cancelado_en"],
    "cuota": ["id", "credito_id", "numero", "vencimiento", "capital", "interes", "iva", "seguro", "punitorio",
              "pagado", "estado", "pagada_en"],
    "pago_credito": ["operacion_id", "credito_id", "monto", "imputacion", "creado_en"],
}

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def q6(x) -> Decimal:
    return D(x).quantize(Q6, rounding=ROUND_HALF_UP)


def iso(dt: datetime | None) -> str | None:
    return None if dt is None else dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


DISPOSITIVO_DEMO = "f47ac10b-58cc-4372-a567-0e02b2c3d479"


def sha(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def tasa_ars(dt: datetime) -> Decimal:
    for (t0, v0), (t1, v1) in zip(ANCLAS_ARS, ANCLAS_ARS[1:]):
        if t0 <= dt <= t1:
            f = D((dt - t0).total_seconds()) / D((t1 - t0).total_seconds())
            return q6(v0 + (v1 - v0) * f)
    return ANCLAS_ARS[-1][1] if dt > ANCLAS_ARS[-1][0] else ANCLAS_ARS[0][1]


def tasa(moneda: str, dt: datetime) -> Decimal:
    return tasa_ars(dt) if moneda == "ARS" else q6(TASA_FIJA[moneda])


# ---------------------------------------------------------------------------
# Libro mayor en memoria
# ---------------------------------------------------------------------------


@dataclass
class Libro:
    rng: random.Random
    filas: dict = field(default_factory=lambda: defaultdict(list))
    saldo: dict = field(default_factory=lambda: defaultdict(lambda: D(0)))
    cuentas: dict = field(default_factory=dict)  # (usuario_id, moneda) -> cuenta_id
    _seq: int = 0

    def nuevo_id(self) -> str:
        return str(uuid.UUID(int=self.rng.getrandbits(128), version=4))

    # -- entidades --------------------------------------------------------
    def usuario(self, nombre, pais, segmento, fecha_registro, uid=None, email=None) -> str:
        uid = uid or self.nuevo_id()
        email = (email or f"usuario-{uid[:8]}@ejemplo.test").lower()
        self.filas["usuario"].append(dict(id=uid, email=email, nombre=nombre, pais_residencia=pais,
                                          segmento=segmento, fecha_registro=iso(fecha_registro),
                                          estado="activo"))
        return uid

    def cuenta(self, usuario_id, moneda) -> str:
        cid = self.nuevo_id()
        self.cuentas[(usuario_id, moneda)] = cid
        self.filas["cuenta"].append(dict(id=cid, usuario_id=usuario_id, moneda=moneda,
                                         tipo="principal", saldo="0.000000", version=0))
        return cid

    def dispositivo(self, usuario_id, etiqueta, desde, hasta, confiable=True, huella=None) -> str:
        did = self.nuevo_id()
        self.filas["dispositivo"].append(dict(
            id=did, usuario_id=usuario_id, huella_hash=sha(huella or f"disp-{did}"), etiqueta=etiqueta,
            primer_uso=iso(desde), ultimo_uso=iso(hasta), confiable=str(confiable).lower()))
        return did

    def destinatario(self, usuario_id, nombre, pais, relacion, metodo, fecha_alta,
                     estado="activo", ident=None) -> str:
        did = self.nuevo_id()
        ident = ident or f"{self.rng.randrange(10**9, 10**10)}"
        self.filas["destinatario"].append(dict(
            id=did, usuario_id=usuario_id, nombre=nombre, pais=pais,
            moneda=dict((p, m) for p, _, m in PAISES)[pais], relacion=relacion, metodo=metodo,
            identificador_enmascarado=f"•••• {ident[-4:]}", identificador_hash=sha(ident),
            fecha_alta=iso(fecha_alta), estado=estado))
        return did

    # -- operaciones ------------------------------------------------------
    def operacion(self, usuario_id, tipo, fecha, *, monto_origen, moneda_origen,
                  asientos, monto_usd, monto_destino=None, moneda_destino=None,
                  tasa_aplicada=None, comision_usd=D(0), ruta=None, destinatario_id=None,
                  comercio_id=None, categoria=None, descripcion=None, mensaje=None,
                  dispositivo_id=None, padre_id=None, estado="completada",
                  permitir_negativo=False) -> str:
        """asientos: lista de (moneda, monto_con_signo) sobre las cuentas del usuario."""
        oid = self.nuevo_id()
        for moneda, monto in asientos:
            cid = self.cuentas[(usuario_id, moneda)]
            nuevo = self.saldo[cid] + monto
            if nuevo < 0 and not permitir_negativo:
                raise ValueError(f"Saldo negativo en {moneda} de {usuario_id} el {iso(fecha)}: {nuevo}")
            self.saldo[cid] = nuevo
            self._seq += 1
            self.filas["asiento"].append(dict(operacion_id=oid, cuenta_id=cid, monto=str(q6(monto)),
                                              creado_en=iso(fecha), _orden=(fecha, self._seq)))
        self.filas["operacion"].append(dict(
            id=oid, usuario_id=usuario_id, tipo=tipo, estado=estado,
            monto_origen=str(q6(monto_origen)), moneda_origen=moneda_origen,
            monto_destino=None if monto_destino is None else str(q6(monto_destino)),
            moneda_destino=moneda_destino, monto_usd=str(q6(monto_usd)),
            tasa_aplicada=None if tasa_aplicada is None else str(q6(tasa_aplicada)),
            comision_usd=str(q6(comision_usd)), ruta=ruta, destinatario_id=destinatario_id,
            comercio_id=comercio_id, categoria=categoria, descripcion=descripcion,
            mensaje=mensaje, dispositivo_id=dispositivo_id, operacion_padre_id=padre_id,
            disponible_desde=None, clave_idempotencia=f"gen-{oid}", fecha=iso(fecha),
            completada_en=iso(fecha) if estado == "completada" else None))
        return oid

    def saldo_de(self, usuario_id, moneda) -> Decimal:
        return self.saldo[self.cuentas[(usuario_id, moneda)]]

    # atajos de negocio ---------------------------------------------------
    def ingreso(self, u, fecha, usd, descripcion, disp):
        return self.operacion(u, "ingreso", fecha, monto_origen=usd, moneda_origen="USD",
                              asientos=[("USD", usd)], monto_usd=usd, categoria="ingresos",
                              descripcion=descripcion, dispositivo_id=disp)

    def recarga(self, u, fecha, monto, moneda, disp):
        return self.operacion(u, "recarga", fecha, monto_origen=monto, moneda_origen=moneda,
                              asientos=[(moneda, monto)], monto_usd=q6(monto / tasa(moneda, fecha)),
                              descripcion=f"Recarga desde banco local ({moneda})", dispositivo_id=disp)

    def conversion_a_usd(self, u, fecha, monto_local, moneda, usd, disp, padre_id=None,
                         descripcion="Conversión a dólares digitales"):
        return self.operacion(u, "conversion", fecha, monto_origen=monto_local, moneda_origen=moneda,
                              monto_destino=usd, moneda_destino="USD", monto_usd=usd,
                              tasa_aplicada=q6(monto_local / usd),
                              asientos=[(moneda, -monto_local), ("USD", usd)],
                              categoria="conversiones", descripcion=descripcion,
                              dispositivo_id=disp, padre_id=padre_id)

    def envio(self, u, fecha, usd, dest_id, dest_moneda, disp, nombre, comision=D("0.50"),
              mensaje=None, permitir_negativo=False):
        return self.operacion(u, "envio", fecha, monto_origen=usd, moneda_origen="USD",
                              monto_destino=q6(usd * tasa(dest_moneda, fecha)),
                              moneda_destino=dest_moneda, monto_usd=usd,
                              tasa_aplicada=q6(D(1) / tasa(dest_moneda, fecha)),
                              comision_usd=comision, ruta="dolar_digital_qr",
                              asientos=[("USD", -(usd + comision))], destinatario_id=dest_id,
                              categoria="envios", descripcion=f"Envío a {nombre}", mensaje=mensaje,
                              dispositivo_id=disp, permitir_negativo=permitir_negativo)

    def gasto(self, u, fecha, usd, comercio_id, categoria, nombre, disp):
        return self.operacion(u, "gasto", fecha, monto_origen=usd, moneda_origen="USD",
                              asientos=[("USD", -usd)], monto_usd=usd, comercio_id=comercio_id,
                              categoria=categoria, descripcion=nombre, dispositivo_id=disp)

    def reporte(self, operacion_id, tipo_estafa, fecha):
        self.filas["reporte_fraude"].append(dict(
            id=self.nuevo_id(), operacion_id=operacion_id, origen="sintetico",
            tipo_estafa=tipo_estafa, confirmado="true", creado_en=iso(fecha)))


# ---------------------------------------------------------------------------
# Referencia
# ---------------------------------------------------------------------------


def cargar_referencia(lb: Libro) -> dict:
    lb.filas["moneda"] = [dict(codigo=c, nombre=n, decimales=d, es_digital=str(e).lower())
                          for c, n, d, e in MONEDAS]
    lb.filas["pais"] = [dict(codigo=c, nombre=n, moneda_local=m, activo="true") for c, n, m in PAISES]
    lb.filas["categoria"] = [dict(codigo=c, nombre=n) for c, n in CATEGORIAS]
    comercios = {}
    for nombre, cat, pais, susc in COMERCIOS:
        cid = lb.nuevo_id()
        comercios[nombre] = (cid, cat)
        lb.filas["comercio"].append(dict(id=cid, nombre=nombre, categoria=cat, pais=pais,
                                         es_suscripcion=str(susc).lower()))
    dia = INICIO_TASAS
    while dia <= FIN_TASAS:
        for m, _, _, _ in MONEDAS:
            lb.filas["tasa_cambio"].append(dict(moneda=m, unidades_por_usd=str(tasa(m, dia)),
                                                vigente_desde=iso(dia), fuente="simulada"))
        dia += timedelta(days=1)
    return comercios


# ---------------------------------------------------------------------------
# Valeria: semilla con las cifras exactas de los mockups
# ---------------------------------------------------------------------------

# Cifras que la semilla DEBE reproducir (se verifican al final)
ESPERADO_VALERIA = {
    "nov_recibido": D("2400"), "nov_n_recibidos": 2,
    "nov_enviado": D("400"), "nov_n_envios": 2, "nov_comisiones": D("1.00"),
    "nov_gastado": D("610"), "nov_n_gastos": 9,
    "anio_mama_total": D("2200"), "anio_mama_n": 11, "anio_mama_comisiones": D("5.50"),
    "anio_carlos_total": D("300"), "anio_carlos_n": 2,
    "ahorro_usd_desde_marzo": D("500"), "ahorro_ars_desde_marzo": D("574000"),
    "saldo_usd": D("1941.50"), "saldo_ars": D("1629400"),
    "recarga_envio_usd": D("80.10"), "recarga_envio_ars": D("112140"),
}


def generar_valeria(lb: Libro, comercios: dict) -> str:
    def f(mes, dia, hora=15, minuto=0, anio=2026):
        return datetime(anio, mes, dia, hora, minuto, tzinfo=UTC)

    u = lb.usuario("Valeria Rojas", "AR", "freelancer", f(10, 15, anio=2025),
                   uid="00000000-0000-4000-8000-00000000a1e1", email="valeria@demo.mandale.test")
    lb.cuenta(u, "USD")
    lb.cuenta(u, "ARS")
    # Dispositivo fijo de la demo (VITE_DISPOSITIVO_DEMO, infra/desplegar.sh): confiable, R4 no suma
    disp = lb.dispositivo(u, "Chrome en Android", f(10, 15, anio=2025), f(11, 27), huella=DISPOSITIVO_DEMO)
    mama = lb.destinatario(u, "Mamá", "BO", "familia", "billetera", f(12, 20, anio=2025), ident="59171234567")
    carlos = lb.destinatario(u, "Carlos", "PE", "familia", "cuenta_bancaria", f(5, 28), ident="19104455667788")
    lb.destinatario(u, "Diego", "CL", "amigo", "billetera", f(2, 10), ident="56998765432")

    C = {k: v for k, v in comercios.items()}

    def g(fecha, usd, nombre):
        cid, cat = C[nombre]
        lb.gasto(u, fecha, D(usd), cid, cat, nombre, disp)

    # Conversiones de ahorro (pesos -> USD) de marzo a octubre: 419,90 USD por 461.860 ARS.
    # Con la de noviembre (80,10 USD por 112.140 ARS) suman 500 USD por 574.000 ARS.
    usd_ahorro = [D("50")] * 6 + [D("59.90"), D("60")]
    meses_ahorro = list(range(3, 11))
    total_ars_obj = D("461860")
    k_u = sum(k * x for k, x in enumerate(usd_ahorro))
    a = (total_ars_obj - D(30) * k_u) / sum(usd_ahorro)       # tasas a + 30k, crecientes
    ars_ahorro = [(x * (a + 30 * k)).quantize(D("1"), ROUND_HALF_UP) for k, x in enumerate(usd_ahorro)]
    ars_ahorro[-1] = total_ars_obj - sum(ars_ahorro[:-1])       # cuadre exacto

    # Ingresos de enero a octubre (dos pagos por mes) y compras del mes; el saldo USD
    # cierra cada mes en 300 y octubre en 472,40, para que el 5 de noviembre falten 80,10.
    pago1 = D("750")
    pagos2 = {1: D("650"), 2: D("380"), 3: D("330"), 4: D("340"), 5: D("350"),
              6: D("430"), 7: D("360"), 8: D("340"), 9: D("350"), 10: D("480")}
    objetivo_cierre = {m: D("300") for m in range(1, 10)}
    objetivo_cierre[10] = D("472.40")

    for mes in range(1, 12):
        lb.recarga(u, f(mes, 1, 13), D("203400") if mes == 11 else D("200000"), "ARS", disp)

    for mes in range(1, 11):
        lb.ingreso(u, f(mes, 2, 14), pago1, "Pago de cliente · Canadá", disp)
        g(f(mes, 3), "320", "Arriendo apartamento")
        lb.envio(u, f(mes, 5), D("200"), mama, "BOB", disp, "Mamá", mensaje="Lo del mes, ma")
        g(f(mes, 8), "32", "Internet hogar")
        g(f(mes, 10), "60", "Luz")
        g(f(mes, 12, 10), "48", "Plan celular")
        g(f(mes, 12, 11), "11.99", "Música streaming")
        g(f(mes, 14), "15.02", "Video streaming")
        g(f(mes, 15), "15", "Almacenamiento en la nube")
        if mes == 6:
            lb.envio(u, f(6, 10, 18), D("100"), carlos, "PEN", disp, "Carlos")
        lb.ingreso(u, f(mes, 16, 14), pagos2[mes], "Pago de cliente · Estudio Norte", disp)
        if mes >= 3:
            k = mes - 3
            lb.conversion_a_usd(u, f(mes, 22), ars_ahorro[k], "ARS", usd_ahorro[k], disp)
        # compras del mes: lo necesario para cerrar en el objetivo
        compras = lb.saldo_de(u, "USD") - objetivo_cierre[mes]
        if compras <= 0:
            raise ValueError(f"Diseño de Valeria inválido en el mes {mes}: compras={compras}")
        g(f(mes, 20), compras, "Supermercado")

    # Noviembre (cifras de los mockups)
    g(f(11, 1, 12), "320", "Arriendo apartamento")
    g(f(11, 2, 12), "32", "Internet hogar")
    envio_mama = lb.nuevo_id()  # se reserva para poder referenciarlo como padre
    # La conversión se registra 1 minuto antes del envío; el envío es su padre.
    ars_nov, usd_nov = D("112140"), D("80.10")
    conv_id = lb.conversion_a_usd(u, f(11, 5, 14, 59), ars_nov, "ARS", usd_nov, disp,
                                  descripcion="Recarga desde pesos para envío")
    env_id = lb.envio(u, f(11, 5), D("200"), mama, "BOB", disp, "Mamá", mensaje="Lo del mes, ma")
    for op in lb.filas["operacion"]:
        if op["id"] == conv_id:
            op["operacion_padre_id"] = env_id
    del envio_mama
    lb.ingreso(u, f(11, 10, 14), D("1200"), "Pago de cliente · Estudio Norte", disp)
    g(f(11, 12, 9), "60", "Luz")
    g(f(11, 12, 10), "48", "Plan celular")
    g(f(11, 12, 11), "11.99", "Música streaming")
    g(f(11, 12, 11, 2), "11.99", "Música streaming")  # cobro duplicado
    g(f(11, 14), "15.02", "Video streaming")
    g(f(11, 15), "15", "Almacenamiento en la nube")
    lb.envio(u, f(11, 18, 18), D("200"), carlos, "PEN", disp, "Carlos")
    g(f(11, 20), "96", "Supermercado")
    lb.ingreso(u, f(11, 25, 14), D("1200"), "Pago de cliente · Canadá", disp)
    return u


# ---------------------------------------------------------------------------
# Usuarios sintéticos
# ---------------------------------------------------------------------------

NOMBRES = ["Ana", "Luis", "María", "Jorge", "Camila", "Pedro", "Lucía", "Andrés", "Sofía",
           "Diego", "Paula", "Mateo", "Daniela", "Santiago", "Valentina", "Juan", "Gabriela",
           "Carlos", "Fernanda", "José", "Isabel", "Tomás", "Natalia", "Felipe", "Laura"]
APELLIDOS = ["Gómez", "Rodríguez", "Pérez", "Martínez", "García", "López", "Sánchez", "Ramírez",
             "Torres", "Flores", "Rojas", "Vargas", "Castro", "Mendoza", "Quispe", "Mamani"]
CORREDORES = [("AR", "BO", 18), ("AR", "PE", 10), ("CL", "PE", 14), ("CL", "BO", 8), ("CL", "CO", 10),
              ("BR", "BO", 8), ("AR", "BR", 7), ("BR", "AR", 6), ("CO", "PE", 5), ("PE", "CO", 5),
              ("CO", "BR", 4), ("PE", "BO", 5)]
RELACIONES = [("Mamá", "familia"), ("Papá", "familia"), ("Hermano", "familia"), ("Hermana", "familia"),
              ("Tía", "familia"), ("Abuela", "familia"), ("Hijo", "familia")]


def generar_sinteticos(lb: Libro, comercios: dict, n: int, rng: random.Random, tasa_victimas: float):
    inicio, fin = datetime(2025, 12, 1, tzinfo=UTC), datetime(2026, 11, 27, tzinfo=UTC)
    lista_comercios = list(comercios.items())
    pesos = [w for *_, w in CORREDORES]

    for i in range(n):
        origen, destino, _ = rng.choices(CORREDORES, weights=pesos)[0]
        moneda_local = dict((p, m) for p, _, m in PAISES)[origen]
        moneda_dest = dict((p, m) for p, _, m in PAISES)[destino]
        registro = inicio - timedelta(days=rng.randint(30, 400))
        u = lb.usuario(f"{rng.choice(NOMBRES)} {rng.choice(APELLIDOS)}", origen,
                       rng.choices(["migrante", "freelancer", "familia"], [6, 3, 1])[0], registro)
        lb.cuenta(u, "USD")
        if moneda_local != "USD":
            lb.cuenta(u, moneda_local)
        disp = lb.dispositivo(u, rng.choice(["Chrome en Android", "Safari en iPhone", "Chrome en Windows"]),
                              registro, fin)
        habituales = []
        for nombre, rel in rng.sample(RELACIONES, rng.randint(1, 3)):
            habituales.append((lb.destinatario(u, nombre, destino, rel, "billetera",
                                               registro + timedelta(days=rng.randint(1, 20))), nombre))

        tipico = q6(D(str(round(rng.lognormvariate(5.0, 0.5), 2))))      # ~150 USD
        frecuencia = rng.choice([7, 15, 30])
        ingreso_mensual = q6(tipico * D(30) / D(frecuencia) * D("1.9"))
        eventos = []  # (fecha, tipo, datos)

        dia = inicio + timedelta(days=rng.randint(0, 5))
        while dia < fin:
            eventos.append((dia.replace(hour=14), "ingreso", None))
            dia += timedelta(days=15)
        dia = inicio + timedelta(days=rng.randint(2, frecuencia))
        while dia < fin:
            hora = min(22, max(7, int(rng.gauss(rng.randint(9, 20), 1.5))))
            eventos.append((dia.replace(hour=hora, minute=rng.randint(0, 59)), "envio", None))
            dia += timedelta(days=frecuencia + rng.randint(-2, 2))
        dia = inicio + timedelta(days=rng.randint(0, 6))
        while dia < fin:
            eventos.append((dia.replace(hour=rng.randint(8, 21)), "gasto", None))
            dia += timedelta(days=rng.randint(3, 9))
        if moneda_local != "USD" and rng.random() < 0.6:
            dia = inicio + timedelta(days=rng.randint(10, 40))
            while dia < fin:
                eventos.append((dia.replace(hour=12), "ahorro", None))
                dia += timedelta(days=30)
        if rng.random() < tasa_victimas:
            eventos.extend(_planear_estafa(inicio + timedelta(days=rng.randint(130, 350),
                                                              hours=rng.randint(0, 23)),
                                           rng.choice(TIPOS_ESTAFA), tipico, rng))
        eventos.sort(key=lambda e: e[0])

        episodio = {}  # destinatario y dispositivo del episodio de estafa
        for fecha, tipo, extra in eventos:
            if tipo == "ingreso":
                lb.ingreso(u, fecha, q6(ingreso_mensual / 2 * D(str(round(rng.uniform(0.85, 1.15), 3)))),
                           "Pago recibido", disp)
            elif tipo == "envio":
                monto = q6(tipico * D(str(round(rng.lognormvariate(0, 0.2), 3))))
                if fecha.month == 12 and rng.random() < 0.6:
                    monto = q6(monto * D("1.8"))
                if rng.random() < 0.03:  # destinatario nuevo legítimo
                    dest = (lb.destinatario(u, rng.choice(["Amigo", "Primo", "Arrendador"]), destino,
                                            rng.choice(["amigo", "otro"]), "cuenta_bancaria",
                                            fecha - timedelta(minutes=rng.randint(3, 40))), "contacto nuevo")
                    habituales.append(dest)
                else:
                    dest = rng.choice(habituales)
                d_usado = disp
                if rng.random() < 0.02:  # segundo dispositivo legítimo
                    d_usado = lb.dispositivo(u, "Navegador nuevo", fecha, fecha, confiable=False)
                _asegurar_saldo(lb, u, fecha, monto + D("0.50"), disp)
                lb.envio(u, fecha, monto, dest[0], moneda_dest, d_usado, dest[1])
            elif tipo == "gasto":
                nombre, (cid, cat) = rng.choice(lista_comercios)
                monto = q6(D(str(round(rng.uniform(5, 90), 2))))
                _asegurar_saldo(lb, u, fecha, monto, disp)
                lb.gasto(u, fecha, monto, cid, cat, nombre, disp)
            elif tipo == "ahorro":
                usd = q6(D(str(rng.choice([20, 30, 50, 80]))))
                local = q6(usd * tasa(moneda_local, fecha))
                lb.recarga(u, fecha - timedelta(hours=1), local, moneda_local, disp)
                lb.conversion_a_usd(u, fecha, local, moneda_local, usd, disp)
            elif tipo == "estafa":
                _envio_estafa(lb, u, fecha, extra, rng, episodio, disp)


def _asegurar_saldo(lb: Libro, u, fecha, necesario: Decimal, disp):
    """Si el saldo USD no alcanza, entra un ingreso justo antes (pago de cliente)."""
    falta = necesario - lb.saldo_de(u, "USD")
    if falta > 0:
        lb.ingreso(u, fecha - timedelta(minutes=30), q6(falta + D("25")), "Pago recibido", disp)


def _planear_estafa(fecha, tipo, tipico, rng) -> list:
    """Devuelve los envíos del episodio como eventos sueltos, para procesarlos en orden cronológico."""
    if tipo == "cuenta_tomada":
        t = fecha.replace(hour=rng.randint(1, 4), minute=rng.randint(0, 59))
        out = []
        for _ in range(rng.randint(2, 4)):
            out.append((t, "estafa", dict(tipo=tipo, monto=None)))
            t += timedelta(minutes=rng.randint(3, 25))
        return out
    if tipo == "inversion_falsa":
        monto, t, out = q6(tipico * D("0.6")), fecha, []
        for _ in range(rng.randint(3, 5)):
            out.append((t, "estafa", dict(tipo=tipo, monto=monto)))
            t += timedelta(hours=rng.uniform(4, 30))
            monto = q6(monto * D(str(round(rng.uniform(1.4, 2.0), 2))))
        return out
    factor = {"falso_familiar": (3, 5), "falso_reclutador": (1, 2),
              "falso_soporte": (2, 4), "falso_vendedor": (1, 2.5)}[tipo]
    return [(fecha, "estafa", dict(tipo=tipo, monto=q6(tipico * D(str(round(rng.uniform(*factor), 2))))))]


def _envio_estafa(lb: Libro, u, t, datos, rng, episodio, disp):
    tipo = datos["tipo"]
    if "dest" not in episodio:
        pais = rng.choice([p for p, _, _ in PAISES])
        episodio["moneda"] = dict((p, m) for p, _, m in PAISES)[pais]
        episodio["dest"] = lb.destinatario(
            u, rng.choice(["Juan P.", "Soporte Cuenta", "M. Inversiones", "Ana G.", "Talento Global"]),
            pais, "otro", "cuenta_bancaria", t - timedelta(minutes=rng.randint(2, 15)), estado="reportado")
        if tipo == "cuenta_tomada":
            episodio["disp"] = lb.dispositivo(u, "Navegador desconocido", t, t, confiable=False)
    d = episodio.get("disp", disp)
    monto = datos["monto"]
    if monto is None:  # cuenta tomada: % del saldo disponible
        disponible = lb.saldo_de(u, "USD") - D("0.50")
        if disponible <= D("5"):
            return
        monto = q6(disponible * D(str(round(rng.uniform(0.4, 0.95), 2))))
    else:
        _asegurar_saldo(lb, u, t, monto + D("0.50"), disp)
    oid = lb.envio(u, t, monto, episodio["dest"], episodio["moneda"], d, "destinatario nuevo")
    lb.reporte(oid, tipo, t + timedelta(days=rng.randint(0, 3)))


# ---------------------------------------------------------------------------
# Exportación y verificación
# ---------------------------------------------------------------------------


def ordenar_operaciones(ops: list[dict]) -> list[dict]:
    sin_padre = [o for o in ops if not o["operacion_padre_id"]]
    con_padre = [o for o in ops if o["operacion_padre_id"]]
    return sin_padre + con_padre


def exportar(lb: Libro, carpeta: Path):
    carpeta.mkdir(parents=True, exist_ok=True)
    lb.filas["asiento"].sort(key=lambda a: a["_orden"])
    lb.filas["operacion"] = ordenar_operaciones(lb.filas["operacion"])
    for tabla, cols in COLUMNAS.items():
        with open(carpeta / f"{tabla}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for fila in lb.filas[tabla]:
                w.writerow({c: ("" if fila.get(c) is None else fila.get(c)) for c in cols})


def verificar_integridad(lb: Libro):
    ids = {t: {r["id"] for r in lb.filas[t]} for t in
           ["usuario", "cuenta", "dispositivo", "destinatario", "comercio", "operacion"]}
    vistos = set()
    for op in ordenar_operaciones(lb.filas["operacion"]):
        if op["operacion_padre_id"]:
            assert op["operacion_padre_id"] in vistos, "padre después de hija"
        vistos.add(op["id"])
        assert op["usuario_id"] in ids["usuario"]
        if op["tipo"] == "envio":
            assert op["destinatario_id"] in ids["destinatario"] and not op["comercio_id"]
        if op["tipo"] == "gasto":
            assert op["comercio_id"] in ids["comercio"] and not op["destinatario_id"]
        assert (op["moneda_destino"] is None) == (op["monto_destino"] is None)
    saldos = defaultdict(lambda: D(0))
    for a in sorted(lb.filas["asiento"], key=lambda a: a["_orden"]):
        assert a["cuenta_id"] in ids["cuenta"] and a["operacion_id"] in ids["operacion"]
        saldos[a["cuenta_id"]] += D(a["monto"])
        assert saldos[a["cuenta_id"]] >= 0, f"saldo negativo en {a}"
    correos = [u["email"] for u in lb.filas["usuario"]]
    assert len(correos) == len(set(correos)), "correo duplicado"
    pares = [(a["operacion_id"], a["cuenta_id"]) for a in lb.filas["asiento"]]
    assert len(pares) == len(set(pares)), "asiento duplicado (operacion, cuenta)"


def cifras_valeria(lb: Libro, u: str) -> dict:
    ops = [o for o in lb.filas["operacion"] if o["usuario_id"] == u and o["estado"] == "completada"]
    dest = {d["id"]: d["nombre"] for d in lb.filas["destinatario"] if d["usuario_id"] == u}
    nov = [o for o in ops if o["fecha"].startswith("2026-11")]
    anio = [o for o in ops if o["fecha"].startswith("2026")]
    s = lambda xs, col="monto_usd": sum((D(o[col]) for o in xs), D(0))
    env = lambda xs, nombre: [o for o in xs if o["tipo"] == "envio" and dest.get(o["destinatario_id"]) == nombre]
    conv = [o for o in ops if o["tipo"] == "conversion" and o["moneda_destino"] == "USD"
            and o["fecha"] >= "2026-03-01"]
    rec = [o for o in nov if o["tipo"] == "conversion" and o["operacion_padre_id"]]
    return {
        "nov_recibido": s([o for o in nov if o["tipo"] == "ingreso"]),
        "nov_n_recibidos": len([o for o in nov if o["tipo"] == "ingreso"]),
        "nov_enviado": s([o for o in nov if o["tipo"] == "envio"]),
        "nov_n_envios": len([o for o in nov if o["tipo"] == "envio"]),
        "nov_comisiones": s([o for o in nov if o["tipo"] == "envio"], "comision_usd"),
        "nov_gastado": s([o for o in nov if o["tipo"] == "gasto"]),
        "nov_n_gastos": len([o for o in nov if o["tipo"] == "gasto"]),
        "anio_mama_total": s(env(anio, "Mamá")), "anio_mama_n": len(env(anio, "Mamá")),
        "anio_mama_comisiones": s(env(anio, "Mamá"), "comision_usd"),
        "anio_carlos_total": s(env(anio, "Carlos")), "anio_carlos_n": len(env(anio, "Carlos")),
        "ahorro_usd_desde_marzo": s(conv, "monto_destino"),
        "ahorro_ars_desde_marzo": s(conv, "monto_origen"),
        "saldo_ars": lb.saldo_de(u, "ARS"),
        "recarga_envio_usd": s(rec, "monto_destino"), "recarga_envio_ars": s(rec, "monto_origen"),
        "saldo_usd": lb.saldo_de(u, "USD"),
    }


def construir(modo: str, n: int, semilla: int, tasa_victimas: float):
    rng = random.Random(semilla)
    lb = Libro(rng=rng)
    comercios = cargar_referencia(lb)
    u = generar_valeria(lb, comercios)
    if modo == "completo":
        generar_sinteticos(lb, comercios, n, rng, tasa_victimas)
    # Crédito e inversiones: al final, para no cambiar a Valeria ni a los sintéticos (ml/personas_credito.py)
    personas_credito.generar_personas(lb, tasa)
    personas_credito.generar_valores_cuota(lb)
    personas_credito.verificar(lb)
    verificar_integridad(lb)
    cifras = cifras_valeria(lb, u)
    errores = {k: (cifras[k], v) for k, v in ESPERADO_VALERIA.items() if D(cifras[k]) != D(v)}
    if errores:
        raise AssertionError(f"Cifras de Valeria no coinciden: {errores}")
    return lb, cifras


def main():
    # En Windows la consola usa cp1252 y no puede imprimir "→" ni "·": forzar UTF-8
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Genera los CSV de Mándale (datos sintéticos).")
    ap.add_argument("--modo", choices=["semilla", "completo", "ambos"], default="ambos")
    ap.add_argument("--usuarios", type=int, default=300)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--tasa-victimas", type=float, default=0.45)
    ap.add_argument("--salida", default="ml/data")
    args = ap.parse_args()

    modos = ["semilla", "completo"] if args.modo == "ambos" else [args.modo]
    for modo in modos:
        lb, cifras = construir(modo, args.usuarios, args.semilla, args.tasa_victimas)
        carpeta = Path(args.salida) / modo
        exportar(lb, carpeta)
        envios = [o for o in lb.filas["operacion"] if o["tipo"] == "envio"]
        print(f"[{modo}] → {carpeta}/")
        for t in COLUMNAS:
            print(f"   {t:<15} {len(lb.filas[t]):>7}")
        if modo == "completo":
            fraude = len(lb.filas["reporte_fraude"])
            print(f"   envíos con estafa: {fraude} de {len(envios)} ({fraude / max(1, len(envios)):.1%})")
        print(f"   Valeria: saldo USD {cifras['saldo_usd']:.2f} · saldo ARS {cifras['saldo_ars']:.0f} "
              f"· todas las cifras de los mockups verificadas")


if __name__ == "__main__":
    main()
