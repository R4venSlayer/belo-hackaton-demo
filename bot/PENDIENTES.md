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

## Contrato vigente

La consulta de movimientos devuelve filas individuales y cursor, y las alertas agrupan los IDs de cobros duplicados. Rendimiento usa valor_hoy_local y pesos_usados. Los comandos pendientes deben consumir estos nombres de §5. El cliente debe presentar el mensaje de respaldo al recibir 503 de IA.
