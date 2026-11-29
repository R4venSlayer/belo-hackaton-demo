import type { Op } from "./api";

/*
 * Decisiones posibles de un envío, en el orden en que la UI debe mostrarlas.
 * Es lógica pura (sin React ni red) para poder probarla y para que la pantalla
 * de seguimiento no invente reglas distintas a las del backend.
 */
export type Decision =
  | "proposito"
  | "esperar"
  | "confirmar"
  | "parcial"
  | "cancelar";

export function decisiones(op: Op | undefined, ahora = Date.now()): Decision[] {
  if (!op || (op.estado !== "pendiente" && op.estado !== "pausada")) return [];
  const pendiente = op.estado === "pendiente";
  const pausada = op.estado === "pausada";
  const riesgo = op.riesgo;
  if (!riesgo) return pausada ? ["cancelar"] : ["cancelar"];

  const opciones = riesgo.opciones || [];
  const disponible =
    pausada &&
    Boolean(op.disponible_desde) &&
    ahora >= Date.parse(op.disponible_desde as string);
  const salida: Decision[] = [];

  // Primero, lo que hace falta para poder decidir.
  if (pendiente && riesgo.pedir_proposito) salida.push("proposito");
  else if (pendiente && opciones.includes("esperar")) salida.push("esperar");

  // Después, la decisión recomendada.
  if (
    !salida.includes("proposito") &&
    ((pendiente && opciones.includes("confirmar")) || disponible)
  )
    salida.push("confirmar");

  if (
    (pendiente || pausada) &&
    opciones.includes("parcial") &&
    (riesgo.monto_parcial_max_usd ?? 0) > 0
  )
    salida.push("parcial");

  salida.push("cancelar");
  return salida;
}

/** ¿La operación ya no admite confirmación? (vencida localmente o finalizada). */
export function vencida(
  op: Pick<Op, "estado"> | undefined,
  desde: string | undefined,
  ahora = Date.now(),
): boolean {
  if (!op || op.estado !== "pendiente" || !desde) return false;
  return ahora - Date.parse(desde) >= 30 * 60 * 1000;
}

/* M5 de docs/PLAN_MULTIMONEDA.md: cuenta desde la que se paga. */
export type CuentaSaldo = { moneda: string; saldo: number };

/** Cuenta preseleccionada: la moneda_pago del borrador si la persona tiene esa cuenta; si no, USD. */
export function origenInicial(
  cuentas: CuentaSaldo[],
  monedaPago?: string | null,
): string {
  const m = (monedaPago || "").toUpperCase();
  return m && cuentas.some((c) => c.moneda === m) ? m : "USD";
}

/** ¿El saldo de la cuenta cubre el débito que calculó la API? Solo compara; no hace cuentas de dinero. */
export function alcanza(
  saldo: number | null | undefined,
  debito: number | null | undefined,
): boolean {
  return saldo != null && debito != null && saldo >= debito;
}
