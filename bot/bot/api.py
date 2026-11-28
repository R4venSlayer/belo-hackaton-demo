"""Cliente HTTP del backend (red interna de Docker)."""
import httpx

from .config import Config


class Api:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.cliente = httpx.AsyncClient(base_url=cfg.api_url, timeout=20)

    def _headers(self, chat_id: int | None) -> dict:
        h = {"X-Service-Key": self.cfg.service_key}
        if chat_id is not None:
            h["X-Chat-Id"] = str(chat_id)
        return h

    async def get(self, ruta: str, chat_id: int | None = None) -> dict:
        if self.cfg.use_mock:
            return {"ok": True, "mock": True}
        r = await self.cliente.get(ruta, headers=self._headers(chat_id))
        r.raise_for_status()
        return r.json()
