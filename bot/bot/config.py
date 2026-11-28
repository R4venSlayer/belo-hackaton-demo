"""Configuración del bot leída del entorno (o de un .env en desarrollo)."""
import os

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()


class Config(BaseModel):
    telegram_token: str = ""
    api_url: str = "http://app:8000/api"
    service_key: str = ""
    use_mock: bool = False
    log_level: str = "INFO"


def cargar() -> Config:
    return Config(
        telegram_token=os.environ.get("TELEGRAM_TOKEN", ""),
        api_url=os.environ.get("API_URL", "http://app:8000/api").rstrip("/"),
        service_key=os.environ.get("SERVICE_KEY", ""),
        use_mock=os.environ.get("USE_MOCK", "false").lower() == "true",
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
    )
