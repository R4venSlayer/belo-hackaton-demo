/*
 * Formato único de dinero, tasas, porcentajes y fechas.
 *
 * El locale sale del país de /api/me (Valeria es AR, no CO) y, si no hay, del navegador.
 * Reglas: montos con los decimales de su moneda (catálogo §4: COP y CLP sin decimales, el resto 2),
 * tasas con 2-6, porcentajes con 2, horas en 24 h y fechas
 * relativas (Hoy / Ayer) en las listas. Nada de `es-CO` fijo ni de sumar dinero en el cliente.
 */

const POR_PAIS: Record<string, string> = {
  AR: "es-AR",
  BO: "es-BO",
  BR: "pt-BR",
  CL: "es-CL",
  CO: "es-CO",
  PE: "es-PE",
};

let locale =
  typeof navigator !== "undefined" && navigator.language
    ? navigator.language
    : "es-419";

/** Ajusta el locale al país de la persona (p. ej. "AR" → es-AR). */
export function setPais(pais?: string | null) {
  const next = pais ? POR_PAIS[pais.trim().toUpperCase()] : undefined;
  if (next) locale = next;
}
export const getLocale = () => locale;

const decimal = (n: number, min: number, max: number) =>
  new Intl.NumberFormat(locale, {
    minimumFractionDigits: min,
    maximumFractionDigits: max,
  }).format(n);

// Decimales por moneda (los de mandale.moneda). setDecimales los reemplaza con los de GET /api/catalogos.
const DECIMALES: Record<string, number> = {
  USD: 2, USDT: 6, ARS: 2, BOB: 2, BRL: 2, CLP: 0, COP: 0, PEN: 2,
};
export function setDecimales(monedas: { codigo: string; decimales: number }[] = []) {
  for (const m of monedas)
    if (m && typeof m.decimales === "number") DECIMALES[m.codigo] = m.decimales;
}
export const decimalesDe = (currency = "") => DECIMALES[currency] ?? 2;

/** Monto con los decimales de su moneda y el código: "1.941,50 USD", "800.000 COP". */
export function money(
  value: number | string | null | undefined,
  currency = "",
): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  const d = decimalesDe(currency);
  return decimal(n, d, d) + (currency ? " " + currency : "");
}

/** Tasa de cambio: 2 decimales si es ≥ 100, 4 si es ≥ 1 y 6 si es menor ("0,004897"). Sin moneda. */
export function rate(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  const a = Math.abs(n);
  return decimal(n, 2, a >= 100 ? 2 : a >= 1 ? 4 : 6);
}

/** Porcentaje con 2 decimales y coma: "21,95 %". Sin el signo: lo pone quien lo muestra. */
export function percent(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return decimal(n, 2, 2) + " %";
}

const DIA = 86_400_000;
const dia = (d: Date) =>
  new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

function campo(fecha: Intl.DateTimeFormatPart[], tipo: string) {
  return fecha.find((p) => p.type === tipo)?.value || "";
}

function fechaCorta(d: Date) {
  const partes = new Intl.DateTimeFormat(locale, {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).formatToParts(d);
  const mes = campo(partes, "month").replace(/\.$/, "");
  return `${campo(partes, "day")} ${mes} ${campo(partes, "year")}`;
}

/** Fecha relativa para listas: "Hoy", "Ayer" o "5 oct 2026". */
export function date(value: string | null | undefined): string {
  if (!value) return "—";
  // Una fecha sin hora ("2026-11-28") se lee al mediodía local: UTC la correría un día.
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? new Date(value + "T12:00:00")
    : new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  const dias = Math.round((dia(new Date()) - dia(d)) / DIA);
  if (dias === 0) return "Hoy";
  if (dias === 1) return "Ayer";
  return fechaCorta(d);
}

/** Hora en 24 h: "16:36". */
export function time(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat(locale, {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(d);
}

/** Fecha y hora: "Hoy, 16:36" o "5 oct 2026, 16:36". */
export function dateTime(value: string | null | undefined): string {
  const d = date(value);
  if (d === "—") return "—";
  return `${d}, ${time(value)}`;
}

/** Mes de una serie ("2026-11"): "noviembre de 2026" o "nov 2026". */
export function month(
  value: string | null | undefined,
  style: "long" | "short" = "long",
): string {
  if (!value) return "—";
  const m = /^(\d{4})-(\d{2})$/.exec(value);
  const d = m
    ? new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, 1, 12))
    : new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  const partes = new Intl.DateTimeFormat(locale, {
    month: style,
    year: "numeric",
    timeZone: "UTC",
  }).formatToParts(d);
  const mes = campo(partes, "month").replace(/\.$/, "");
  return `${mes}${style === "long" ? " de " : " "}${campo(partes, "year")}`;
}

/** Monto para un <input>: "200000" o "200,5" (sin agrupación). */
export function amountInput(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "";
  return String(value).replace(".", ",");
}

const NOMBRES_PAIS: Record<string, string> = {
  AR: "Argentina",
  BO: "Bolivia",
  BR: "Brasil",
  CL: "Chile",
  CO: "Colombia",
  PE: "Perú",
};
/** Nombre del país para la UI ("AR" → "Argentina"). */
export function countryName(code?: string | null): string {
  if (!code) return "";
  const key = code.toUpperCase();
  return NOMBRES_PAIS[key] || key;
}
