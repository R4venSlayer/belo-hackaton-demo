import assert from "node:assert/strict";
import test from "node:test";
import {
  mensajeError,
  monedasDestino,
  normalizarMonto,
  origenesCambio,
} from "../src/cambio.ts";
import { money, setPais } from "../src/formato.ts";

// M7b de docs/PLAN_MULTIMONEDA.md: pantalla "Cambiar" (contrato §7.11).

const catalogo = [
  { codigo: "USD", decimales: 2, es_digital: false },
  { codigo: "USDT", decimales: 6, es_digital: true },
  { codigo: "ARS", decimales: 2, es_digital: false },
  { codigo: "COP", decimales: 0, es_digital: false },
];

test("origen: solo las cuentas con saldo, USD primero", () => {
  const cuentas = [
    { moneda: "ARS", saldo: 1629400 },
    { moneda: "PEN", saldo: 0 },
    { moneda: "USD", saldo: 1941.5 },
  ];
  assert.deepEqual(
    origenesCambio(cuentas).map((c) => c.moneda),
    ["USD", "ARS"],
  );
});

test("destino: monedas del catálogo distintas del origen y sin las digitales", () => {
  assert.deepEqual(monedasDestino(catalogo, "ARS"), ["USD", "COP"]);
  assert.deepEqual(monedasDestino(catalogo, "USD"), ["ARS", "COP"]);
});

test("el monto se lee con coma decimal y puntos de miles, sin hacer cuentas", () => {
  assert.equal(normalizarMonto("140.000"), "140000");
  assert.equal(normalizarMonto("100,5"), "100.5");
  assert.equal(normalizarMonto("1.234,56"), "1234.56");
  assert.equal(normalizarMonto("0"), null);
  assert.equal(normalizarMonto("abc"), null);
  assert.equal(normalizarMonto(""), null);
});

test("mensaje del mínimo con el monto que devuelve la API, en la moneda de origen", () => {
  setPais("AR");
  const e = { code: "datos_invalidos", message: "x", details: { minimo_origen: 4000, moneda: "COP" } };
  assert.equal(mensajeError(e, money), "El mínimo para convertir es 4.000 COP.");
});

test("mensaje de saldo insuficiente con lo que falta", () => {
  setPais("AR");
  const e = { code: "saldo_insuficiente", message: "x", details: { faltan: 370600, moneda: "ARS" } };
  assert.equal(mensajeError(e, money), "No te alcanza: faltan 370.600,00 ARS.");
});

test("otros errores muestran el mensaje de la API", () => {
  const e = { code: "datos_invalidos", message: "Elige una moneda distinta de la de origen.", details: {} };
  assert.equal(mensajeError(e, money), "Elige una moneda distinta de la de origen.");
});
