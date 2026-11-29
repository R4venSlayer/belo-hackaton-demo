import assert from "node:assert/strict";
import test from "node:test";
import { alcanza, decisiones, origenInicial, vencida } from "../src/envio.ts";
import type { Op } from "../src/api.ts";

const base = (estado: string, nivel: string, opciones: string[], extra = {}) =>
  ({
    operacion_id: "op",
    estado,
    riesgo: { nivel, opciones, pedir_proposito: false, senales: [], ...extra },
    resumen: {},
  }) as unknown as Op;

test("riesgo bajo: confirmar y cancelar", () => {
  assert.deepEqual(decisiones(base("pendiente", "bajo", ["confirmar", "cancelar"])), [
    "confirmar",
    "cancelar",
  ]);
});

test("riesgo medio: propósito primero y cancelar", () => {
  const op = base("pendiente", "medio", ["responder_proposito", "cancelar"], {
    pedir_proposito: true,
  });
  assert.deepEqual(decisiones(op), ["proposito", "cancelar"]);
});

test("riesgo alto: esperar, parcial y cancelar (cancelar al final)", () => {
  const op = base("pendiente", "alto", ["cancelar", "esperar", "parcial"], {
    monto_parcial_max_usd: 100,
  });
  assert.deepEqual(decisiones(op), ["esperar", "parcial", "cancelar"]);
});

test("en pausa antes del tiempo no se confirma", () => {
  const op = base("pausada", "alto", ["cancelar", "esperar", "parcial"], {
    monto_parcial_max_usd: 100,
  });
  op.disponible_desde = new Date(Date.now() + 60_000).toISOString();
  assert.deepEqual(decisiones(op), ["parcial", "cancelar"]);
});

test("en pausa con el tiempo cumplido se puede confirmar", () => {
  const op = base("pausada", "alto", ["cancelar", "esperar", "parcial"], {
    monto_parcial_max_usd: 100,
  });
  op.disponible_desde = new Date(Date.now() - 1000).toISOString();
  assert.deepEqual(decisiones(op), ["confirmar", "parcial", "cancelar"]);
});

test("completada o cancelada no ofrece acciones", () => {
  assert.deepEqual(decisiones(base("completada", "bajo", ["confirmar"])), []);
  assert.deepEqual(decisiones(base("cancelada", "alto", ["cancelar"])), []);
});

test("sin evaluación solo permite cancelar", () => {
  const op = { ...base("pendiente", "bajo", []), riesgo: null } as unknown as Op;
  assert.deepEqual(decisiones(op), ["cancelar"]);
});

test("una cotización vence a los 30 minutos", () => {
  const op = { estado: "pendiente" } as Op;
  const ahora = Date.now();
  assert.equal(vencida(op, new Date(ahora - 29 * 60_000).toISOString(), ahora), false);
  assert.equal(vencida(op, new Date(ahora - 31 * 60_000).toISOString(), ahora), true);
  assert.equal(vencida({ estado: "pausada" } as Op, new Date(0).toISOString(), ahora), false);
});

// --- M5 de docs/PLAN_MULTIMONEDA.md: cuenta de origen ---

const cuentas = [
  { moneda: "USD", saldo: 1941.5 },
  { moneda: "ARS", saldo: 1629400 },
];

test("sin moneda_pago en el borrador, se paga desde USD", () => {
  assert.equal(origenInicial(cuentas, undefined), "USD");
  assert.equal(origenInicial(cuentas, null), "USD");
});

test("con moneda_pago de una cuenta propia, se preselecciona esa cuenta", () => {
  assert.equal(origenInicial(cuentas, "ARS"), "ARS");
  assert.equal(origenInicial(cuentas, "ars"), "ARS");
});

test("moneda_pago sin cuenta propia no se supone: queda USD", () => {
  assert.equal(origenInicial(cuentas, "BOB"), "USD");
});

test("alcanza compara el saldo con el débito que dio la API", () => {
  assert.equal(alcanza(1629400, 200700), true);
  assert.equal(alcanza(1629400, 1629700), false);
  assert.equal(alcanza(undefined, 200700), false);
});
