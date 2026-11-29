"""Puntaje, categoría, producto y límite (docs/PLAN_CREDITO_E_INVERSIONES.md §5.1–§5.3).

Determinista y explicable: cada factor guarda sus puntos y una frase para la persona.
Nunca se usan el segmento, la nacionalidad, el país de origen, el género ni la edad.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.cuentas.models import Usuario
from apps.envios.servicios import tasa_vigente
from apps.operaciones.models import Operacion

from .calculo import D, piso2, q2, valor_presente
from .models import Credito, Cuota, ParametroPaisCredito, PerfilFinanciero, TarifaCredito

VERSION = "credito-v1"
BASE = {"A": 700, "B": 600, "C": 500, "D": 400, "E": 250}
ORDEN = "ABCDE"
CAPACIDAD = D("0.30")          # la cuota no supera el 30 % del ingreso considerado
MARGEN_OBSERVADO = D("1.1")     # ingreso observado en la app × 1,1
ESCALON = D("0.25")             # primer crédito: 25 % del tope; +25 % cada 3 cuotas a tiempo
MESES_VENTANA = 6
CUOTAS_PARA_SUBIR = 3


class SinPerfil(Exception):
    pass


@dataclass
class Evaluacion:
    usuario: Usuario
    perfil: PerfilFinanciero
    parametro: ParametroPaisCredito
    puntaje: int
    categoria: str
    factores: list[dict]
    moneda: str
    ingreso_considerado: Decimal = D(0)
    cuota_maxima: Decimal = D(0)
    limite: Decimal = D(0)
    producto: str | None = None
    tarifa: TarifaCredito | None = None
    motivo: str | None = None          # código si no hay oferta
    motivo_texto: str | None = None
    como_mejorar: list[str] = field(default_factory=list)
    escalon: Decimal | None = None
    garantia_disponible: Decimal | None = None


def _f(factor: str, puntos: int, explicacion: str) -> dict:
    return {"factor": factor, "puntos": int(puntos), "explicacion": explicacion}


def _meses(desde: datetime, hasta: datetime) -> int:
    return (hasta.year - desde.year) * 12 + hasta.month - desde.month - (hasta.day < desde.day)


def _inicio_ventana(hoy: date) -> date:
    m = hoy.month - 1 - (MESES_VENTANA - 1)
    return date(hoy.year + m // 12, m % 12 + 1, 1)


def convertir(monto: Decimal, de: str, a: str) -> Decimal:
    """Con la tasa vigente (unidades por USD) de cada moneda."""
    if de == a:
        return monto
    usd = monto if de == "USD" else monto / tasa_vigente(de)
    return usd if a == "USD" else usd * tasa_vigente(a)


def tarifa_vigente(producto: str, categoria: str, moneda: str) -> TarifaCredito | None:
    return (TarifaCredito.objects.filter(producto=producto, categoria=categoria, moneda_id=moneda,
                                         vigente_desde__lte=timezone.now())
            .order_by("-vigente_desde").first())


def historial_cuotas(usuario: Usuario) -> tuple[int, int, int]:
    """(cuotas a tiempo, atrasos de más de 5 días, cuotas a tiempo desde el último atraso)."""
    a_tiempo = atrasos = racha = 0
    for c in Cuota.objects.filter(credito__usuario=usuario, estado="pagada").order_by("pagada_en"):
        dias = (c.pagada_en.date() - c.vencimiento).days
        if dias <= 0:
            a_tiempo += 1
            racha += 1
        elif dias > 5:
            atrasos += 1
            racha = 0
    return a_tiempo, atrasos, racha


def en_mora(usuario: Usuario, hoy: date) -> bool:
    return Cuota.objects.filter(credito__usuario=usuario, credito__estado__in=("vigente", "en_mora"),
                                estado__in=("pendiente", "vencida"), vencimiento__lt=hoy).exists()


def _comportamiento(usuario: Usuario, ahora: datetime) -> tuple[list[dict], Decimal]:
    """Factores de la app y el ingreso mensual observado en USD."""
    desde = _inicio_ventana(ahora.date())
    ops = Operacion.objects.filter(usuario=usuario, estado="completada", fecha__date__gte=desde)
    ingresos: dict[date, Decimal] = {}
    for fecha, usd in ops.filter(tipo="ingreso").values_list("fecha", "monto_usd"):
        mes = fecha.date().replace(day=1)
        ingresos[mes] = ingresos.get(mes, D(0)) + usd
    meses_activo = max(1, min(MESES_VENTANA, _meses(usuario.fecha_registro.replace(day=1), ahora) + 1))
    observado = sum(ingresos.values(), D(0)) / meses_activo
    factores = []

    m = len(ingresos)
    factores.append(_f("ingresos_regulares", round(80 * m / MESES_VENTANA),
                       f"Recibiste ingresos en {m} de los últimos {MESES_VENTANA} meses." if m
                       else "Todavía no recibiste ingresos en la app."))

    if m >= 3:
        valores = [float(v) for v in ingresos.values()]
        cv = statistics.pstdev(valores) / statistics.mean(valores)
        puntos, texto = ((40, "Tus ingresos varían poco de un mes a otro.") if cv <= 0.15 else
                         (20, "Tus ingresos son bastante estables.") if cv <= 0.30 else
                         (0, "Tus ingresos cambian bastante de un mes a otro.") if cv <= 0.50 else
                         (-40, "Tus ingresos son muy variables: eso hace más difícil pagar una cuota fija."))
    else:
        puntos, texto = 0, "Todavía no hay suficientes meses para medir la estabilidad de tus ingresos."
    factores.append(_f("estabilidad", puntos, texto))

    meses_envio = {f.date().replace(day=1) for f in ops.filter(tipo="envio").values_list("fecha", flat=True)}
    r = len(meses_envio)
    factores.append(_f("remesas_regulares", round(40 * r / MESES_VENTANA),
                       f"Enviaste plata a tu familia en {r} de los últimos {MESES_VENTANA} meses: muestra constancia."
                       if r else "No hay envíos regulares registrados."))

    saldo_usd = sum((convertir(c.saldo, c.moneda_id, "USD") for c in usuario.cuentas.all()), D(0))
    salidas = ops.filter(tipo__in=("envio", "gasto")).aggregate(s=Sum("monto_usd"))["s"] or D(0)
    gasto_mes = salidas / meses_activo
    razon = saldo_usd / gasto_mes if gasto_mes else (D(1) if saldo_usd > 0 else D(0))
    puntos, texto = ((60, "Tu ahorro cubre más de 3 meses de gastos.") if razon >= 3 else
                     (40, "Tu ahorro cubre al menos un mes de gastos.") if razon >= 1 else
                     (20, "Tienes algo de ahorro guardado.") if razon >= D("0.5") else
                     (0, "Todavía no tienes ahorro guardado."))
    factores.append(_f("ahorro", puntos, texto))

    antig = _meses(usuario.fecha_registro, ahora)
    puntos = 30 if antig >= 24 else 20 if antig >= 12 else 10 if antig >= 6 else 0
    factores.append(_f("antiguedad", puntos, f"Usas la app hace {antig} {'mes' if antig == 1 else 'meses'}."))

    a_tiempo, atrasos, _ = historial_cuotas(usuario)
    if a_tiempo or atrasos:
        texto = f"Pagaste {a_tiempo} cuotas a tiempo en Mándale" + (f" y {atrasos} con atraso." if atrasos else ".")
        factores.append(_f("historial_cuotas", min(150, 20 * a_tiempo) - 60 * atrasos, texto))
    return factores, observado


def categoria_por_puntaje(p: int) -> str:
    return "A" if p >= 800 else "B" if p >= 650 else "C" if p >= 500 else "D" if p >= 350 else "E"


def _obligaciones_creditos(usuario: Usuario, moneda: str) -> Decimal:
    """Cuotas de los créditos vigentes de Mándale, en la moneda del crédito nuevo."""
    return sum((convertir(c.cuota, c.moneda_id, moneda)
                for c in Credito.objects.filter(usuario=usuario, estado__in=("vigente", "en_mora"))), D(0))


def capacidad(cuota_maxima: Decimal, tarifa: TarifaCredito, parametro: ParametroPaisCredito, plazo: int) -> Decimal:
    """Monto que se puede pagar con la cuota máxima: valor presente a la tasa con IVA y seguro."""
    r = tarifa.tna / 12 * (1 + parametro.iva_interes) + tarifa.seguro_mensual
    return piso2(valor_presente(cuota_maxima, r, plazo))


def evaluar(usuario: Usuario, ahora: datetime | None = None) -> Evaluacion:
    ahora = ahora or timezone.now()
    perfil = PerfilFinanciero.objects.filter(usuario=usuario).first()
    if perfil is None:
        raise SinPerfil()
    parametro = ParametroPaisCredito.objects.get(pais_id=usuario.pais_residencia_id)
    factores = [_f("categoria_asesor", BASE[perfil.categoria_asesor],
                   f"Perfil verificado por un asesor: categoría {perfil.categoria_asesor}.")]
    app, observado_usd = _comportamiento(usuario, ahora)
    factores += app
    puntaje = max(0, min(1000, sum(f["puntos"] for f in factores)))

    # El comportamiento en la app puede bajar la categoría. Subirla por encima de la del asesor exige
    # historial de pago en Mándale (3 cuotas a tiempo), y como mucho un escalón.
    a_tiempo, _, racha = historial_cuotas(usuario)
    techo = max(0, ORDEN.index(perfil.categoria_asesor) - (1 if a_tiempo >= CUOTAS_PARA_SUBIR else 0))
    por_puntaje = ORDEN.index(categoria_por_puntaje(puntaje))
    categoria = ORDEN[max(por_puntaje, techo)]

    moneda = perfil.moneda_ingreso_id
    ev = Evaluacion(usuario, perfil, parametro, puntaje, categoria, factores, moneda)
    if techo > por_puntaje:
        ev.como_mejorar.append(f"Paga {CUOTAS_PARA_SUBIR} cuotas a tiempo en Mándale para poder subir de categoría.")

    # Bloqueos: sin oferta, con el motivo
    if usuario.estado != "activo":
        return _sin_oferta(ev, "cuenta_bloqueada", "Tu cuenta no está activa.")
    if perfil.vigente_hasta < ahora:
        return _sin_oferta(ev, "perfil_vencido", "Tu perfil verificado venció: pide a tu asesor que lo actualice.")
    if en_mora(usuario, ahora.date()):
        ev.como_mejorar.insert(0, "Paga la cuota vencida para volver a pedir un crédito.")
        return _sin_oferta(ev, "mora_vigente", "Tienes una cuota vencida sin pagar.")

    # Ingreso considerado y cuota máxima, en la moneda del ingreso
    observado = convertir(observado_usd, "USD", moneda)
    ev.ingreso_considerado = q2(min(perfil.ingreso_mensual_verificado, observado * MARGEN_OBSERVADO))
    obligaciones = perfil.obligaciones_mensuales + _obligaciones_creditos(usuario, moneda)
    ev.cuota_maxima = max(D(0), q2(CAPACIDAD * ev.ingreso_considerado - obligaciones))

    tarifa = tarifa_vigente("personal", categoria, moneda) if categoria in "ABC" else None
    if tarifa is not None:
        ev.producto, ev.tarifa = "personal", tarifa
        limite = min(tarifa.monto_max, capacidad(ev.cuota_maxima, tarifa, parametro, tarifa.plazo_max_meses))
        if categoria in "CD" or _meses(usuario.fecha_registro, ahora) < 6:
            ev.escalon = min(D(1), ESCALON * (1 + racha // CUOTAS_PARA_SUBIR))
            limite = min(limite, q2(tarifa.monto_max * ev.escalon))
            if ev.escalon < 1:
                ev.como_mejorar.append(f"Cada {CUOTAS_PARA_SUBIR} cuotas pagadas a tiempo tu límite sube un 25 % "
                                       "del máximo de tu categoría.")
        if limite < tarifa.monto_min:
            return _sin_oferta(ev, "sin_capacidad_pago", "Con tus ingresos y obligaciones, la cuota no entra.")
        ev.limite = piso2(limite)
        return _consejos(ev)

    # Sin crédito personal: crédito constructor, garantizado con el propio ahorro en USD
    constructor = tarifa_vigente("constructor", "D", "USD")
    if categoria == "E" or constructor is None:
        ev.como_mejorar.append("Recibe tus ingresos en la app y ahorra cada mes para construir tu historial.")
        return _sin_oferta(ev, "sin_oferta", "Por ahora no tenemos un crédito para tu perfil.")
    ev.moneda, ev.producto, ev.tarifa = "USD", "constructor", constructor
    ev.ingreso_considerado = q2(convertir(ev.ingreso_considerado, moneda, "USD"))
    ev.cuota_maxima = q2(convertir(ev.cuota_maxima, moneda, "USD"))
    ev.garantia_disponible = usuario.cuenta("USD").saldo
    limite = min(constructor.monto_max, piso2(constructor.garantia * ev.garantia_disponible),
                 capacidad(ev.cuota_maxima, constructor, parametro, constructor.plazo_max_meses))
    ev.como_mejorar.append("El crédito constructor usa tu ahorro como garantía: pagándolo a tiempo construyes "
                           "historial para un crédito personal.")
    if limite < constructor.monto_min:
        ev.como_mejorar.append(f"Ahorra al menos {q2(constructor.monto_min / constructor.garantia)} USD para "
                               "usarlos como garantía.")
        return _sin_oferta(ev, "sin_ahorro", "Necesitas ahorro en dólares para usarlo como garantía.")
    ev.limite = piso2(limite)
    return _consejos(ev)


def _consejos(ev: Evaluacion) -> Evaluacion:
    por = {f["factor"]: f["puntos"] for f in ev.factores}
    if por.get("ahorro", 0) < 40:
        ev.como_mejorar.append("Guarda en la app al menos un mes de tus gastos.")
    if por.get("ingresos_regulares", 0) < 80:
        ev.como_mejorar.append("Recibe tus ingresos en Mándale todos los meses.")
    return ev


def _sin_oferta(ev: Evaluacion, motivo: str, texto: str) -> Evaluacion:
    ev.limite, ev.producto, ev.tarifa, ev.motivo, ev.motivo_texto = D(0), None, None, motivo, texto
    return _consejos(ev)
