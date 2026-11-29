# Propuesta de cambio de contrato — campos aditivos

> Para el backend. Nace de dos hallazgos de la revisión de UI (`01-CRITICA.md` P0-4 y P0-7).
> Son **campos nuevos y opcionales**: según la regla de cambios de `contratos_api.md` §0, agregar
> campos opcionales está permitido; no se quita, renombra ni cambia nada existente.
> Sin estos dos campos, la UI no puede mostrar el total que sale de la cuenta (P0-4) ni dejar de
> hacer una petición por fila (P0-7).

**Estado (2026-11-28): aplicado.** El backend implementó `total_debitado_usd` en cotizar,
evaluar, confirmar y detalle, los campos de la operación en `/me/movimientos`,
`clave_idempotencia` en `GET /envios/{id}` (confirmación cruzada) y el dispositivo demo
sembrado como confiable. Ver `c0ddf13` y la sección 5 de `06-VALIDACION-REDISENO.md`.
Se mantiene el documento como registro de la propuesta y de sus casos de verificación.

---

## 1. `total_debitado_usd` en cotización, evaluación y confirmación

**Problema.** La UI muestra "USD 291,72 + comisión 0,50" y **el total (292,22) no existe en ninguna
respuesta**. El contrato §1 prohíbe que el frontend haga aritmética de dinero, así que sumarlo en
React sería una violación; y el dato es el más importante de la pantalla.

**Cambio.** Agregar el campo en tres lugares:

### 1.1 `POST /api/envios/cotizar` — dentro de cada ruta

```json
{
  "monto_usd": 291.72, "moneda_destino": "BOB", "tasa": 6.855948,
  "rutas": [
    {
      "ruta": "dolar_digital_qr",
      "comision_usd": 0.5,
      "monto_destino": 2000.0,
      "llega_en": "segundos",
      "recomendada": true,
      "total_debitado_usd": 292.22
    }
  ]
}
```

- `total_debitado_usd = monto_usd + comision_usd` **de esa ruta** (en cotizar conviven varias rutas
  con comisiones distintas, por eso va por ruta y no en la raíz).
- Si la ruta tiene recarga asociada, el total **no** la incluye: la recarga es una operación aparte
  y se muestra con su propio monto (`recarga.monto_local`).

### 1.2 `POST /api/envios/{id}/confirmar` — en la raíz de la respuesta

```json
{
  "operacion_id": "…", "estado": "completada", "completada_en": "2026-11-28T21:07:00Z",
  "monto_usd": 291.72, "comision_usd": 0.5, "total_debitado_usd": 292.22,
  "monto_destino": 2000.0, "moneda_destino": "BOB",
  "recarga": null,
  "saldos": { "USD": 1649.28, "ARS": 1629400.0 }
}
```

### 1.3 `resumen` de `evaluar` y `GET /api/envios/{id}`

```json
"resumen": {
  "monto_usd": 291.72, "comision_usd": 0.5, "total_debitado_usd": 292.22,
  "monto_destino": 2000.0, "moneda_destino": "BOB", "recarga_usd": 0.0
}
```

**Regla de cálculo (para el backend):** `Decimal(monto_usd) + Decimal(comision_usd)`, con la misma
precisión `NUMERIC(20,6)` y serialización numérica actual. No se redondea en el backend: la UI
formatea a 2 decimales.

---

## 2. Campos de la operación en `GET /api/me/movimientos`

**Problema.** La lista no trae el estado ni el monto de destino del envío, así que la UI pide
`GET /api/envios/{id}` **por cada fila**: 4 llamadas extra en Inicio, 12 en Historial (medido en la
pestaña Red). Además la fila muestra el monto de destino y hoy no lo tiene.

**Cambio.** Agregar a cada elemento de `movimientos[]` (todos opcionales para el cliente):

```json
{
  "id": "…", "fecha": "2026-11-28T21:07:00Z", "tipo": "envio", "estado": "completada",
  "categoria": "envios", "descripcion": "Envío a Mamá", "contraparte": "Mamá",
  "monto_usd": -292.22, "moneda": "USD", "monto": -292.22,
  "alerta": null,
  "contraparte_id": "5be6128e-18c2-4797-a142-ea7d17be3111",
  "monto_destino": 2000.0,
  "moneda_destino": "BOB",
  "ruta": "dolar_digital_qr",
  "operacion_padre_id": null
}
```

- `estado`: el de la operación (`completada`, etc.). Hoy la vista solo devuelve completadas, pero
  el campo evita que la UI lo asuma y permite incluirlas en el futuro sin otro cambio.
- `contraparte_id`: el destinatario o comercio, para enlazar el detalle.
- `monto_destino` / `moneda_destino`: lo que recibe la persona. En gastos e ingresos van en `null`.
- `ruta`: la ruta del envío, para el detalle. `null` en el resto.
- `operacion_padre_id`: permite agrupar la recarga con su envío.

**Compatibilidad:** aditivo. Cualquier cliente que ignore los campos nuevos sigue funcionando; el
bot no los usa.

---

## 3. Lo que **no** se pide (para acotar)

- No se pide endpoint de gasto por comercio, ni de búsqueda, ni de conversión: fuera del alcance.
- No se pide cambiar `monto_usd` (que ya incluye la comisión en envíos): la UI muestra ese número
  como "salió de tu cuenta" y el nuevo `total_debitado_usd` como "lo que pagas", que son el mismo
  valor en un envío completado. Se mantiene la semántica actual.
- No se pide un `locale` en `/api/me`: la UI deduce locale y zona del navegador (`Intl`), y usa
  `pais` para el formato regional.

---

## 4. Cómo se verifica

| Llamada | Resultado esperado |
|---|---|
| `cotizar` 2.000 BOB a Mamá | `rutas[0].total_debitado_usd == 292.22` (291,72 + 0,50) |
| `confirmar` esa operación | `total_debitado_usd == 292.22` y `saldos.USD == 1.649,28` |
| `GET /me/movimientos?limite=4` | 4 elementos con `estado`, `monto_destino`, `moneda_destino`, `ruta`; la UI ya no llama a `/envios/{id}` |
| `GET /me/movimientos` con un gasto | `monto_destino`, `moneda_destino` y `ruta` en `null`; `contraparte_id` = comercio |

Con esos cuatro casos, la UI puede borrar el N+1 y mostrar el total sin violar §1.
