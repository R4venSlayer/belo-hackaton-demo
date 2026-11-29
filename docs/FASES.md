# Mándale: plan por fases

Objetivo: pasar de un demo a un **prototipo funcional**: usuarios reales con sesión, saldos y movimientos persistidos, cotizaciones con **tasas en vivo** de servicios públicos, validación real de cuentas, detección de estafas con IA (Gemini) y confirmación por un segundo canal (Telegram).

Límite del reto: **no se usan datos reales de usuarios ni se mueve dinero real**. La ejecución pasa por la capa `proveedor` (hoy un libro contable interno, `ProveedorSandbox`), lista para conectar un proveedor regulado.

Stack: **Django 5 + DRF** (backend), **Angular** (frontend), bot de Telegram, Docker + Caddy.

| Fase | Rama / PR | Entrega | Integraciones externas |
|---|---|---|---|
| **0. Base** | `feat/fase-0-base` | Configuración por entorno (`.env` local y Docker), dependencias, IA configurable, autenticación por sesión, este plan. | — |
| **1. Núcleo** | `feat/fase-1-nucleo` | Modelos (perfil, billetera, movimientos, destinatarios, envíos), validadores de cuentas por país, verificación de destinatario, motor de rutas y de riesgo, API de registro/sesión, cotizar, evaluar, ejecutar, cancelar, historial. Ledger con saldos reales en la base. | — |
| **2. Datos en vivo** | `feat/fase-2-integraciones` | Tasas y bancos reales con caché y respaldo si el servicio cae. ETA en días hábiles con feriados. | ExchangeRate-API (open.er-api.com), CriptoYa (USDC por exchange), DolarApi (AR), datos.gov.co (TRM de Colombia), BrasilAPI (bancos y participantes Pix), Nager.Date (feriados) |
| **3. IA** | `feat/fase-3-ia` | Interpretación de pedidos en lenguaje natural y análisis de mensajes sospechosos con salida estructurada; respaldo local sin clave. | Gemini API (google-genai) |
| **4. Frontend de producto** | `feat/fase-4-frontend` | Registro/inicio de sesión, inicio con saldo y tasas en vivo, flujo de envío (chat → datos → revisión → confirmación), historial, destinatarios. **Se construye sobre la PWA React existente** (decisión del 28-11-2026: React es la entrega del hackatón. Angular, si se retoma, va después y no reemplaza esta entrega; ver `docs/diseno/PENDIENTES.md` U1). | — |
| **5. Segundo canal** | `feat/fase-5-telegram` | Vincular Telegram, avisos de envíos, y **confirmación de envíos de riesgo alto desde Telegram**. | Telegram Bot API |
| **6. Endurecimiento** | `feat/fase-6-calidad` | Límites de uso, auditoría, pruebas de punta a punta, guía de despliegue. | — |

## Principios

1. **Lo crítico es determinista.** Validar una cuenta, cotizar y permitir un envío no dependen de la IA. La IA interpreta y advierte; su señal de riesgo solo puede sumar.
2. **La persona decide.** Ningún envío sale sin confirmación explícita; con riesgo alto, además, se confirma por un segundo canal.
3. **El servidor no confía en el cliente.** Cada ejecución recalcula destinatario, cotización y riesgo.
4. **Los servicios externos pueden caer.** Todo dato externo tiene caché y respaldo; la app nunca se rompe por un tercero.

## Actualización: modelo de datos v2 (rama `feat/modelo-datos`)

El backend usa el modelo de `docs/modelo_datos.md` tal cual: tablas del esquema `mandale` creadas por `db/sql/`
(hitos 1–9 de `db/PLAN.md`) y modelos de Django `managed = False`. Países AR, BO, BR, CL, CO y PE; rutas
`dolar_digital_qr` y `transferencia_bancaria`; envíos como `operacion` + `asiento` + `evaluacion_riesgo`;
contratos del bot de `bot/PLAN.md` §5; IA con Gemini. Las fases 1–5 de arriba describen la versión anterior.
