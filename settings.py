import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    TELEGRAM_BOT_TOKEN: str  # Получить у @BotFather
    TELEGRAM_CHAT_ID: str  # Получить у @userinfobot
    TINKOFF_TOKEN: str
    BASE_DIR: str = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    model_config = SettingsConfigDict(env_file=f"{BASE_DIR}/autosled_bot/.env", extra="ignore") # убрать /autosled_bot


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

print(settings.BASE_DIR)