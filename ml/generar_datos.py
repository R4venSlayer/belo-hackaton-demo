#!/usr/bin/env python3
"""
Generador de datos sinteticos - Copiloto antiestafa (reto "Plata sin fronteras").

TODOS los datos son inventados: no hay usuarios, cuentas ni mensajes reales.
Las tasas de cambio son simuladas y fijas.

Genera 5 archivos CSV en la carpeta de salida:
  usuarios.csv       perfil de cada usuario (pais, corredor, monto tipico, frecuencia...)
  destinatarios.csv  destinatarios de cada usuario (familia habitual, nuevos y cuentas de estafa)
  transacciones.csv  ingresos y envios con saldo, dispositivo, mensaje y etiqueta de estafa
  mensajes.csv       mensajes (normales y de estafa) asociados a los envios, para el LLM
  features.csv       una fila por envio con las variables listas para entrenar el modelo

Uso:
  pip install pandas numpy faker
  python generar_datos.py --usuarios 300 --meses 12 --semilla 42 --salida data
"""

import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

# ---------------------------------------------------------------------------
# Configuracion del mundo simulado
# ---------------------------------------------------------------------------

# Tasas SIMULADAS: unidades de moneda local por 1 USD (dolar digital).
PAISES = {
    "AR": {"nombre": "Argentina", "moneda": "ARS", "tasa": 1400.0, "locale": "es_AR",
           "ciudades": ["Buenos Aires", "Córdoba", "Rosario", "Mendoza", "La Plata"]},
    "BR": {"nombre": "Brasil", "moneda": "BRL", "tasa": 5.5, "locale": "pt_BR",
           "ciudades": ["São Paulo", "Rio de Janeiro", "Florianópolis", "Curitiba"]},
    "BO": {"nombre": "Bolivia", "moneda": "BOB", "tasa": 6.96, "locale": "es_ES",
           "ciudades": ["La Paz", "Santa Cruz", "Cochabamba", "El Alto", "Sucre"]},
    "PE": {"nombre": "Perú", "moneda": "PEN", "tasa": 3.7, "locale": "es_ES",
           "ciudades": ["Lima", "Arequipa", "Trujillo", "Cusco", "Piura"]},
    "CL": {"nombre": "Chile", "moneda": "CLP", "tasa": 950.0, "locale": "es_CL",
           "ciudades": ["Santiago", "Valparaíso", "Antofagasta", "Concepción"]},
    "CO": {"nombre": "Colombia", "moneda": "COP", "tasa": 4000.0, "locale": "es_CO",
           "ciudades": ["Bogotá", "Medellín", "Cali", "Barranquilla", "Bucaramanga"]},
}

# Corredores (pais donde vive el usuario -> pais al que envia) con su peso relativo.
CORREDORES = [
    ("AR", "BO", 0.18), ("AR", "PE", 0.10), ("CL", "PE", 0.14), ("CL", "BO", 0.08),
    ("CL", "CO", 0.10), ("BR", "BO", 0.08), ("AR", "BR", 0.07), ("BR", "AR", 0.06),
    ("CO", "PE", 0.05), ("PE", "CO", 0.05), ("CO", "BR", 0.04), ("PE", "BO", 0.05),
]

SEGMENTOS = ["migrante", "freelancer", "familia"]
RELACIONES = ["mamá", "papá", "hermano", "hermana", "tía", "hijo", "hija", "abuela"]
TRATO = {"mamá": "ma", "papá": "pa", "hermano": "hermano", "hermana": "hermana",
         "tía": "tía", "hijo": "mijo", "hija": "mija", "abuela": "abue"}

TIPOS_ESTAFA = ["falso_familiar", "inversion_falsa", "cuenta_tomada", "falso_vendedor"]

# Mensajes originales escritos para el prototipo. {trato} = como le habla al familiar,
# {monto} = monto en moneda del destino.
MENSAJES = {
    "falso_familiar": [
        "Hola {trato}, soy yo, cambié de número porque se me dañó el celular. Necesito que me mandes {monto} hoy, es urgente, después te explico.",
        "{trato}, estoy en un problema, me retuvieron en la frontera y tengo que pagar una multa ya. Mándame {monto} a esta cuenta, no le digas a nadie.",
        "Hola, le escribo de parte de su familiar, tuvo un accidente y la clínica pide un depósito de {monto} antes de atenderlo. Por favor envíe rápido.",
        "Este es mi número nuevo, guárdalo. Oye {trato}, ¿me prestas {monto}? Te lo devuelvo el viernes, es para algo urgente.",
        "{trato} no me llames que no puedo hablar, solo mándame {monto} a esta cuenta de un amigo, es urgente por favor.",
    ],
    "inversion_falsa": [
        "Invierte {monto} en nuestro fondo de dólares digitales y recibe el doble en 7 días. Cupos limitados, solo hoy.",
        "Felicitaciones, tu primera inversión ya dio ganancias. Para retirarlas debes depositar {monto} de comisión.",
        "Grupo VIP de trading: rendimiento garantizado del 30% semanal. Envía {monto} para activar tu cuenta premium.",
        "Tu cuenta de inversión será bloqueada si no completas el depósito de {monto} antes de medianoche.",
    ],
    "falso_vendedor": [
        "Hola, el celular que viste sigue disponible. Si me transfieres {monto} ahora te lo separo y te lo envío mañana.",
        "Tengo los pasajes con descuento, pero solo si pagas {monto} por transferencia antes de las 6. No acepto tarjeta.",
        "Te dejo la moto en {monto}, pero necesito el pago completo por adelantado, hay otro interesado.",
    ],
    "normal": [
        "Hola {trato}, te mando lo del mes. Un abrazo.",
        "Ahí va lo del arriendo, avísame cuando te llegue.",
        "Para los útiles de los niños, salúdamelos.",
        "Te envío lo que hablamos, saludos a todos por allá.",
        "{trato}, aquí va para la medicina, cuídate mucho.",
        "Lo de la cuota de este mes. Gracias por todo.",
        "Para que pagues el internet y la luz.",
        "¡Feliz cumpleaños! Cómprate algo rico.",
        "{trato}, te mando ya lo de la cita de mañana, perdón la demora.",
        "Un extra por las fiestas, disfrútenlo.",
    ],
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def formatear_monto(valor, moneda):
    return f"{valor:,.0f}".replace(",", ".") + f" {moneda}"


def a_moneda_destino(monto_usd, pais):
    tasa = PAISES[pais]["tasa"]
    return round(monto_usd * tasa, 2), tasa


class Generador:
    def __init__(self, n_usuarios, meses, semilla, tasa_victimas):
        self.n_usuarios = n_usuarios
        self.tasa_victimas = tasa_victimas
        self.rng = np.random.default_rng(semilla)
        random.seed(semilla)
        Faker.seed(semilla)
        self.fakers = {p: Faker(c["locale"]) for p, c in PAISES.items()}

        self.fin = datetime(2026, 11, 1)
        self.inicio = self.fin - timedelta(days=int(meses * 30.4))

        self.usuarios, self.destinatarios = [], []
        self.transacciones, self.mensajes = [], []
        self._dest_id = self._tx_id = self._msg_id = 0

    # -- ids ---------------------------------------------------------------
    def _nuevo_dest(self):
        self._dest_id += 1
        return f"D{self._dest_id:05d}"

    def _nuevo_tx(self):
        self._tx_id += 1
        return f"T{self._tx_id:06d}"

    def _nuevo_msg(self):
        self._msg_id += 1
        return f"M{self._msg_id:05d}"

    # -- entidades ---------------------------------------------------------
    def crear_usuario(self, i):
        origenes = [(o, d) for o, d, _ in CORREDORES]
        pesos = np.array([w for _, _, w in CORREDORES])
        origen, destino = origenes[self.rng.choice(len(origenes), p=pesos / pesos.sum())]
        segmento = self.rng.choice(SEGMENTOS, p=[0.6, 0.25, 0.15])
        usuario = {
            "usuario_id": f"U{i:04d}",
            "nombre": self.fakers[origen].name(),
            "segmento": segmento,
            "pais_residencia": origen,
            "ciudad": random.choice(PAISES[origen]["ciudades"]),
            "pais_destino_habitual": destino,
            "fecha_registro": self.inicio - timedelta(days=int(self.rng.integers(30, 400))),
            "monto_tipico_usd": round(float(self.rng.lognormal(np.log(150), 0.5)), 2),
            "frecuencia_dias": int(self.rng.choice([7, 15, 30], p=[0.15, 0.35, 0.5])),
            "hora_preferida": int(self.rng.integers(8, 21)),
            "dispositivo_principal": f"DEV-{i:04d}-A",
        }
        self.usuarios.append(usuario)
        return usuario

    def crear_destinatario(self, usuario, pais, relacion, fecha_alta, es_estafa=False):
        dest = {
            "destinatario_id": self._nuevo_dest(),
            "usuario_id": usuario["usuario_id"],
            "nombre": self.fakers[pais].name(),
            "pais": pais,
            "relacion": relacion,
            "fecha_alta": fecha_alta,
            "es_cuenta_estafa": int(es_estafa),
        }
        self.destinatarios.append(dest)
        return dest

    def crear_mensaje(self, tipo, trato, monto_destino, moneda, es_estafa):
        plantilla = random.choice(MENSAJES[tipo])
        texto = plantilla.format(trato=trato.capitalize() if plantilla.startswith("{trato}") else trato,
                                 monto=formatear_monto(monto_destino, moneda))
        msg = {"mensaje_id": self._nuevo_msg(), "texto": texto,
               "es_estafa": int(es_estafa), "tipo": tipo}
        self.mensajes.append(msg)
        return msg["mensaje_id"]

    # -- eventos -----------------------------------------------------------
    def eventos_normales(self, u, habituales):
        """Envios regulares a la familia + ingresos periodicos."""
        eventos = []
        pesos = self.rng.dirichlet(np.ones(len(habituales)) * 2)

        # Envios
        t = self.inicio + timedelta(days=int(self.rng.integers(0, u["frecuencia_dias"])))
        while t < self.fin:
            hora = int(np.clip(self.rng.normal(u["hora_preferida"], 1.8), 6, 23))
            fecha = t.replace(hour=hora, minute=int(self.rng.integers(0, 60)))
            monto = float(self.rng.lognormal(np.log(u["monto_tipico_usd"]), 0.22))
            if fecha.month == 12 and self.rng.random() < 0.6:  # extra de fin de ano (legitimo)
                monto *= float(self.rng.uniform(1.5, 2.5))
            dest = habituales[self.rng.choice(len(habituales), p=pesos)]
            eventos.append({"fecha": fecha, "tipo": "envio", "monto_usd": monto,
                            "dest": dest, "estafa": None, "legit_nuevo": False})
            salto = u["frecuencia_dias"] + int(self.rng.integers(-2, 3))
            t += timedelta(days=max(3, salto))

        # Novedades legitimas: destinatario nuevo o dispositivo nuevo (para que no todo lo raro sea estafa)
        for ev in eventos:
            if self.rng.random() < 0.03:
                pais = u["pais_destino_habitual"] if self.rng.random() < 0.7 else random.choice(list(PAISES))
                ev["dest"] = self.crear_destinatario(
                    u, pais, random.choice(["amigo", "primo", "arrendador", "proveedor"]),
                    ev["fecha"] - timedelta(minutes=int(self.rng.integers(2, 30))))
                ev["legit_nuevo"] = True

        # Ingresos (sueldo / pagos de clientes) cada 15 dias
        envio_mensual = u["monto_tipico_usd"] * 30 / u["frecuencia_dias"]
        t = self.inicio + timedelta(days=int(self.rng.integers(0, 15)))
        while t < self.fin:
            monto = envio_mensual * 0.8 * float(self.rng.uniform(0.85, 1.2))
            eventos.append({"fecha": t.replace(hour=int(self.rng.integers(7, 12))),
                            "tipo": "ingreso", "monto_usd": monto, "dest": None, "estafa": None})
            t += timedelta(days=15)
        return eventos

    def eventos_estafa(self, u, habituales):
        """Inyecta un episodio de estafa en el ultimo tercio del periodo."""
        tipo = str(self.rng.choice(TIPOS_ESTAFA, p=[0.4, 0.2, 0.2, 0.2]))
        dias_total = (self.fin - self.inicio).days
        dia = int(self.rng.integers(int(dias_total * 0.4), dias_total - 5))
        base = self.inicio + timedelta(days=dia)
        familiar = random.choice(habituales)
        eventos = []

        def nuevo_dest_estafa(fecha, pais):
            return self.crear_destinatario(u, pais, "desconocido", fecha - timedelta(minutes=int(self.rng.integers(1, 20))),
                                           es_estafa=True)

        if tipo == "falso_familiar":
            fecha = base.replace(hour=int(self.rng.integers(7, 23)), minute=int(self.rng.integers(0, 60)))
            dest = nuevo_dest_estafa(fecha, u["pais_destino_habitual"])
            eventos.append({"fecha": fecha, "tipo": "envio", "dest": dest, "estafa": tipo,
                            "monto_usd": u["monto_tipico_usd"] * float(self.rng.uniform(3, 5)),
                            "trato": TRATO.get(familiar["relacion"], "")})

        elif tipo == "inversion_falsa":
            pais = random.choice([p for p in PAISES if p != u["pais_destino_habitual"]])
            fecha = base.replace(hour=int(self.rng.integers(9, 22)))
            dest = nuevo_dest_estafa(fecha, pais)
            monto = u["monto_tipico_usd"] * float(self.rng.uniform(0.5, 1.0))
            for _ in range(int(self.rng.integers(3, 6))):
                eventos.append({"fecha": fecha, "tipo": "envio", "dest": dest, "estafa": tipo,
                                "monto_usd": monto, "trato": ""})
                fecha += timedelta(hours=float(self.rng.uniform(4, 30)))
                monto *= float(self.rng.uniform(1.4, 2.0))

        elif tipo == "cuenta_tomada":
            pais = random.choice([p for p in PAISES if p not in (u["pais_destino_habitual"], u["pais_residencia"])])
            fecha = base.replace(hour=int(self.rng.integers(1, 5)), minute=int(self.rng.integers(0, 60)))
            dest = nuevo_dest_estafa(fecha, pais)
            n = int(self.rng.integers(2, 5))
            for k in range(n):
                eventos.append({"fecha": fecha, "tipo": "envio", "dest": dest, "estafa": tipo,
                                "monto_usd": None,  # se calcula como % del saldo al simular
                                "pct_saldo": 0.95 if k == n - 1 else float(self.rng.uniform(0.3, 0.5)),
                                "dispositivo": f"DEV-X{self.rng.integers(1000, 9999)}", "trato": ""})
                fecha += timedelta(minutes=float(self.rng.uniform(3, 25)))

        else:  # falso_vendedor
            pais = random.choice([p for p in PAISES if p != u["pais_destino_habitual"]])
            fecha = base.replace(hour=int(self.rng.integers(10, 22)))
            dest = nuevo_dest_estafa(fecha, pais)
            eventos.append({"fecha": fecha, "tipo": "envio", "dest": dest, "estafa": tipo,
                            "monto_usd": u["monto_tipico_usd"] * float(self.rng.uniform(1.0, 2.5)), "trato": ""})
        return eventos

    # -- simulacion secuencial (saldo, dispositivo, mensajes) --------------
    def simular_usuario(self, u, eventos, habituales):
        saldo = u["monto_tipico_usd"] * float(self.rng.uniform(1.5, 3.0))
        dispositivo_2 = f"{u['dispositivo_principal'][:-1]}B"
        usa_segundo = False

        for ev in sorted(eventos, key=lambda e: e["fecha"]):
            if ev["tipo"] == "ingreso":
                self._registrar(u, ev, ev["monto_usd"], saldo, None, None)
                saldo += ev["monto_usd"]
                continue

            # Monto
            if ev.get("pct_saldo") is not None:
                monto = max(5.0, saldo * ev["pct_saldo"])
            else:
                monto = ev["monto_usd"]
            monto = round(monto, 2)

            # Si no alcanza el saldo, entra un ingreso justo antes (recarga legitima)
            if ev["estafa"] != "cuenta_tomada" and saldo < monto:
                recarga = round(monto - saldo + float(self.rng.uniform(20, 80)), 2)
                ev_rec = {"fecha": ev["fecha"] - timedelta(minutes=int(self.rng.integers(10, 120))), "tipo": "ingreso"}
                self._registrar(u, ev_rec, recarga, saldo, None, None)
                saldo += recarga

            # Dispositivo
            if ev["estafa"] == "cuenta_tomada":
                dispositivo = ev["dispositivo"]
            elif self.rng.random() < 0.03 or (usa_segundo and self.rng.random() < 0.3):
                dispositivo, usa_segundo = dispositivo_2, True  # segundo celular del propio usuario
            else:
                dispositivo = u["dispositivo_principal"]

            # Mensaje que acompana el envio
            pais_dest = ev["dest"]["pais"]
            monto_dest, _ = a_moneda_destino(monto, pais_dest)
            moneda = PAISES[pais_dest]["moneda"]
            if ev["estafa"] in ("falso_familiar", "inversion_falsa", "falso_vendedor"):
                msg_id = self.crear_mensaje(ev["estafa"], ev.get("trato") or "", monto_dest, moneda, True)
            elif ev["estafa"] is None and self.rng.random() < 0.2:
                trato = TRATO.get(ev["dest"]["relacion"], "")
                msg_id = self.crear_mensaje("normal", trato, monto_dest, moneda, False)
            else:
                msg_id = None

            self._registrar(u, ev, monto, saldo, dispositivo, msg_id)
            saldo -= monto

    def _registrar(self, u, ev, monto, saldo_antes, dispositivo, msg_id):
        es_envio = ev["tipo"] == "envio"
        pais_dest = ev["dest"]["pais"] if es_envio else u["pais_residencia"]
        monto_dest, tasa = a_moneda_destino(monto, pais_dest)
        self.transacciones.append({
            "tx_id": self._nuevo_tx(),
            "usuario_id": u["usuario_id"],
            "fecha_hora": ev["fecha"],
            "tipo": ev["tipo"],
            "destinatario_id": ev["dest"]["destinatario_id"] if es_envio else None,
            "pais_origen": u["pais_residencia"],
            "pais_destino": pais_dest if es_envio else None,
            "monto_usd": round(monto, 2),
            "moneda_destino": PAISES[pais_dest]["moneda"] if es_envio else None,
            "monto_destino": monto_dest if es_envio else None,
            "tasa_simulada": tasa if es_envio else None,
            "dispositivo_id": dispositivo,
            "saldo_antes_usd": round(saldo_antes, 2),
            "saldo_despues_usd": round(saldo_antes - monto if es_envio else saldo_antes + monto, 2),
            "mensaje_id": msg_id,
            "es_estafa": int(bool(ev.get("estafa"))),
            "tipo_estafa": ev.get("estafa"),
        })

    # -- orquestacion ------------------------------------------------------
    def generar(self):
        for i in range(1, self.n_usuarios + 1):
            u = self.crear_usuario(i)
            habituales = [
                self.crear_destinatario(u, u["pais_destino_habitual"], rel,
                                        u["fecha_registro"] + timedelta(days=int(self.rng.integers(0, 20))))
                for rel in random.sample(RELACIONES, int(self.rng.integers(1, 4)))
            ]
            eventos = self.eventos_normales(u, habituales)
            if self.rng.random() < self.tasa_victimas:
                eventos += self.eventos_estafa(u, habituales)
            self.simular_usuario(u, eventos, habituales)

        tx = pd.DataFrame(self.transacciones).sort_values(["usuario_id", "fecha_hora"]).reset_index(drop=True)
        return (pd.DataFrame(self.usuarios), pd.DataFrame(self.destinatarios), tx, pd.DataFrame(self.mensajes))


# ---------------------------------------------------------------------------
# Features: todo se calcula comparando cada envio con el historial PREVIO del mismo usuario
# ---------------------------------------------------------------------------

def calcular_features(usuarios, destinatarios, tx):
    alta = destinatarios.set_index("destinatario_id")["fecha_alta"]
    disp_principal = usuarios.set_index("usuario_id")["dispositivo_principal"]
    filas = []

    for uid, grupo in tx[tx["tipo"] == "envio"].groupby("usuario_id"):
        montos, horas, fechas = [], [], []
        # Los destinatarios dados de alta antes del primer envio cuentan como conocidos (familia habitual)
        primer_envio = grupo["fecha_hora"].min()
        dests_usuario = destinatarios[destinatarios["usuario_id"] == uid]
        dests_vistos = set(dests_usuario.loc[dests_usuario["fecha_alta"] < primer_envio, "destinatario_id"])
        paises_vistos = set()
        disp_vistos = {disp_principal[uid]}

        for _, r in grupo.sort_values("fecha_hora").iterrows():
            f = r["fecha_hora"]
            media = np.mean(montos) if montos else r["monto_usd"]
            desv = max(np.std(montos), 0.15 * media) if len(montos) >= 3 else 0.5 * media
            hora = f.hour + f.minute / 60
            filas.append({
                "tx_id": r["tx_id"],
                "usuario_id": uid,
                "fecha_hora": f,
                "monto_usd": r["monto_usd"],
                "monto_vs_promedio": round(r["monto_usd"] / media, 3),
                "zscore_monto": round((r["monto_usd"] - media) / desv, 3),
                "destinatario_nuevo": int(r["destinatario_id"] not in dests_vistos),
                "horas_desde_alta_destinatario": round((f - alta[r["destinatario_id"]]).total_seconds() / 3600, 2),
                "pais_destino_nuevo": int(bool(paises_vistos) and r["pais_destino"] not in paises_vistos),
                "hora": round(hora, 2),
                "desvio_hora": round(abs(hora - np.mean(horas)), 2) if horas else 0.0,
                "es_madrugada": int(f.hour < 6),
                "envios_ultimas_24h": sum(1 for x in fechas if (f - x).total_seconds() <= 86400),
                "pct_saldo": round(r["monto_usd"] / r["saldo_antes_usd"], 3) if r["saldo_antes_usd"] > 0 else 1.0,
                "dispositivo_nuevo": int(r["dispositivo_id"] not in disp_vistos),
                "tiene_mensaje": int(pd.notna(r["mensaje_id"])),
                "n_envios_previos": len(montos),
                "es_estafa": r["es_estafa"],
                "tipo_estafa": r["tipo_estafa"],
            })
            montos.append(r["monto_usd"]); horas.append(hora); fechas.append(f)
            dests_vistos.add(r["destinatario_id"]); paises_vistos.add(r["pais_destino"])
            disp_vistos.add(r["dispositivo_id"])

    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Genera datos sinteticos para el copiloto antiestafa.")
    ap.add_argument("--usuarios", type=int, default=300)
    ap.add_argument("--meses", type=int, default=12)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--tasa-victimas", type=float, default=0.45,
                    help="Proporcion de usuarios que sufren un episodio de estafa (default 0.45)")
    ap.add_argument("--salida", default="data")
    args = ap.parse_args()

    gen = Generador(args.usuarios, args.meses, args.semilla, args.tasa_victimas)
    usuarios, destinatarios, tx, mensajes = gen.generar()
    features = calcular_features(usuarios, destinatarios, tx)

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    for nombre, df in [("usuarios", usuarios), ("destinatarios", destinatarios),
                       ("transacciones", tx), ("mensajes", mensajes), ("features", features)]:
        df.to_csv(salida / f"{nombre}.csv", index=False, encoding="utf-8")

    envios = tx[tx["tipo"] == "envio"]
    print(f"Datos generados en ./{salida}/")
    print(f"  usuarios:       {len(usuarios):>6}")
    print(f"  destinatarios:  {len(destinatarios):>6}")
    print(f"  transacciones:  {len(tx):>6}  (envios: {len(envios)}, ingresos: {len(tx) - len(envios)})")
    print(f"  mensajes:       {len(mensajes):>6}")
    print(f"  envios estafa:  {envios['es_estafa'].sum():>6}  ({envios['es_estafa'].mean():.1%} de los envios)")
    print("  por tipo:", envios["tipo_estafa"].value_counts().to_dict())


if __name__ == "__main__":
    main()
