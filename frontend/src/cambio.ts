/*
 * Lógica pura de la pantalla "Cambiar" (contrato §7.11; M7b de docs/PLAN_MULTIMONEDA.md).
 * Sin aritmética de dinero: los montos se calculan en el backend; aquí solo se eligen monedas,
 * se lee el texto del monto y se arman los mensajes con las cifras que devuelve la API.
 */
export type CuentaSaldo = { moneda: string; saldo: number };
export type MonedaCatalogo = { codigo: string; decimales: number; es_digital?: boolean };

/** Cuentas desde las que se puede cambiar: las que tienen saldo, con USD primero. */
export function origenesCambio(cuentas: CuentaSaldo[]): CuentaSaldo[] {
  return cuentas
    .filter((c) => c.saldo > 0)
    .sort((a, b) => (a.moneda === "USD" ? -1 : b.moneda === "USD" ? 1 : 0));
}

/** Monedas a las que se puede cambiar: las del catálogo, distintas del origen y no digitales. */
export function monedasDestino(catalogo: MonedaCatalogo[], desde: string): string[] {
  return catalogo.filter((m) => !m.es_digital && m.codigo !== desde).map((m) => m.codigo);
}

/** "140.000" → "140000"; "1.234,56" → "1234.56". Sin calcular nada: solo normaliza el texto. null si no es válido. */
export function normalizarMonto(texto: string): string | null {
  const raw = texto.trim();
  if (!/^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,6})?$/.test(raw)) return null;
  const normalizado = raw.replace(/\./g, "").replace(",", ".");
  return /[1-9]/.test(normalizado) ? normalizado : null;
}

type ErrorApi = { code?: string; message: string; details?: Record<string, unknown> };

type Formato = (valor: number, moneda: string) => string;

/** Mensajes claros con las cifras de la API: el mínimo (DM6) y lo que falta. `money` es el formateador de montos. */
export function mensajeError(e: ErrorApi, money: Formato): string {
  const d = e.details || {};
  if (e.code === "datos_invalidos" && d.minimo_origen != null)
    return `El mínimo para convertir es ${money(d.minimo_origen as number, String(d.moneda || ""))}.`;
  if (e.code === "saldo_insuficiente" && d.faltan != null)
    return `No te alcanza: faltan ${money(d.faltan as number, String(d.moneda || ""))}.`;
  return e.message;
}
