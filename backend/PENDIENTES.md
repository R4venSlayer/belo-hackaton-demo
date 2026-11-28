# Integración del contrato de la API

- La PWA usa JWT. El bot usa la clave de servicio y el vínculo activo del chat para las consultas personales.
- El bot puede confirmar un enlace con la clave de servicio. Un chat desvinculado obtiene 403 al consultar datos personales. El análisis de estafa admite chats sin vincular.
- Los fallos de Gemini en los dos endpoints de IA devuelven 503. Los avisos de entrega se despachan después del commit.
- El reinicio de la demo requiere la clave de servicio y que esté activa la depuración o DEMO_HABILITADA. Restaura las operaciones y los saldos de Valeria. Conserva sus preferencias, accesos y vínculo de Telegram.
- Los endpoints anteriores de registro, recargas independientes, interpretación de envíos, países y mercado quedan fuera del contrato. Las integraciones del proveedor se usan internamente.
- Swagger se sirve localmente para respetar la CSP de Caddy.
