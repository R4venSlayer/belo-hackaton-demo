# Pendientes de bot/

Decisiones abiertas y coordinación con el backend.

## Estado (28-11-2026)

- **Backend:** todos los contratos de la sección 5 están implementados y probados contra la semilla de Valeria
  (`/telegram/confirmar`, `/telegram/desvincular`, `/me/resumen`, `/me/saldo`, `/me/movimientos`,
  `/me/rendimiento`, `/me/por-destinatario`, `/ia/interpretar`, `/ia/analizar-estafa`). La IA usa Gemini.
- **Bot:** implementados `/start <token>`, `/desvincular` (con confirmación), `/saldo`, `/ayuda` y `/estado`.
  Faltan los hitos 2 (cliente simulado `USE_MOCK` con `mocks.py` y modelos pydantic), 3 (`/resumen`,
  `/movimientos`, `/rendimiento` con botones), 5 (reenviados y `/estafa`), 6 (preguntas libres), 7 (`/privacidad`)
  y las pruebas con `respx`.
- **Avisos (Hito 8):** el backend los manda él mismo al completar un envío (`apps/telegram/avisos.py`) con la
  plantilla del plan y los registra en `mandale.notificacion`; respeta `preferencia.ocultar_montos_telegram`.

## Diferencias con los ejemplos del contrato

- `GET /me/movimientos`: cada cobro duplicado viene como un movimiento propio con `alerta: "cobro_duplicado"`
  (dos filas de −11,99), no sumados en una sola fila de −23,98 como en el ejemplo.
- `GET /me/saldo`: `total_usd` usa la tasa vigente de `mandale.tasa_cambio`. Si el backend registró tasas en
  vivo (CriptoYa), el total difiere del ejemplo (3.105,36 USD con 1.400 ARS/USD).
- `GET /me/rendimiento`: las claves `valor_hoy_<moneda>` y `valor_si_pesos_<moneda>` usan la moneda local del
  usuario (`ars` para Valeria, como el ejemplo). Se agrega `moneda`.
