import assert from "node:assert/strict";
import test from "node:test";
import {
  amountInput,
  countryName,
  date,
  money,
  month,
  percent,
  rate,
  setDecimales,
  setPais,
} from "../src/formato.ts";

test("money usa dos decimales y el locale del país", () => {
  setPais("AR");
  assert.equal(money(1941.5, "USD"), "1.941,50 USD");
  assert.equal(money(0, "USD"), "0,00 USD");
  setPais("PE");
  assert.equal(money(1941.5, "PEN"), "1,941.50 PEN");
  setPais("BO");
  assert.equal(money(2000, "BOB"), "2.000,00 BOB");
});

test("money sin moneda no deja un espacio colgado", () => {
  setPais("AR");
  assert.equal(money(1200, ""), "1.200,00");
});

test("las tasas usan 2 a 4 decimales", () => {
  setPais("AR");
  assert.equal(rate(6.855948), "6,8559");
  assert.equal(rate(1400), "1.400,00");
  assert.equal(rate(null), "—");
});

test("los porcentajes usan coma y dos decimales", () => {
  setPais("AR");
  assert.equal(percent(21.954), "21,95 %");
  assert.equal(percent(-3.1), "-3,10 %");
});

test("las fechas relativas y cortas respetan el locale", () => {
  setPais("AR");
  const hoy = new Date();
  hoy.setHours(12, 0, 0, 0);
  assert.equal(date(hoy.toISOString()), "Hoy");
  const ayer = new Date(hoy);
  ayer.setDate(ayer.getDate() - 1);
  assert.equal(date(ayer.toISOString()), "Ayer");
  assert.equal(date("2020-01-15"), "15 ene 2020");
  assert.equal(date(null), "—");
});

test("una fecha sin hora no se corre un día", () => {
  setPais("AR");
  assert.equal(date("2020-01-01"), "1 ene 2020");
});

test("mes largo y corto desde AAAA-MM", () => {
  setPais("AR");
  assert.equal(month("2026-11"), "noviembre de 2026");
  assert.equal(month("2026-11", "short"), "nov 2026");
});

test("monto de input sin agrupación y con coma decimal", () => {
  assert.equal(amountInput(200000), "200000");
  assert.equal(amountInput(200.5), "200,5");
  assert.equal(amountInput(null), "");
});

test("nombre de país legible", () => {
  assert.equal(countryName("AR"), "Argentina");
  assert.equal(countryName("PE"), "Perú");
  assert.equal(countryName(undefined), "");
});

// --- M5 de docs/PLAN_MULTIMONEDA.md: montos con los decimales de cada moneda (catálogo) ---
test("money usa los decimales de cada moneda", () => {
  setPais("AR");
  assert.equal(money(800000, "COP"), "800.000 COP");
  assert.equal(money(93611, "CLP"), "93.611 CLP");
  assert.equal(money(200700, "ARS"), "200.700,00 ARS");
  assert.equal(money(1941.5, "USD"), "1.941,50 USD");
});

test("los decimales del catálogo reemplazan los de por defecto", () => {
  setPais("AR");
  setDecimales([{ codigo: "ARS", decimales: 0 }]);
  assert.equal(money(200700, "ARS"), "200.700 ARS");
  setDecimales([{ codigo: "ARS", decimales: 2 }]);
  assert.equal(money(200700, "ARS"), "200.700,00 ARS");
});

test("las tasas cruzadas chicas muestran 6 decimales", () => {
  setPais("AR");
  assert.equal(rate(0.004897), "0,004897");
});
