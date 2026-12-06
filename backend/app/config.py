"""Настройки приложения из переменных окружения (файл .env создаёт install.sh)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = ""
    admin_ids: str = ""  # Telegram ID руководителей через запятую
    database_url: str = "postgresql+asyncpg://raspisanie:raspisanie@db:5432/raspisanie"
    webapp_url: str = ""  # https://домен — адрес мини-приложения
    timezone: str = "Europe/Moscow"
    static_dir: str = "/app/static"
    pdf_font: str = str(Path(__file__).parent / "fonts" / "DejaVuSans.ttf")
    pdf_font_bold: str = str(Path(__file__).parent / "fonts" / "DejaVuSans-Bold.ttf")
    run_bot: bool = True
    init_data_max_age: int = 7 * 24 * 3600
    # Только для локальной разработки: запросы с заголовком "Authorization: dev" считаются
    # запросами этого пользователя. В рабочей установке не задаётся.
    dev_user_id: int | None = None

    @property
    def admin_id_list(self) -> list[int]:
        out = []
        for part in self.admin_ids.replace(" ", "").split(","):
            if part.lstrip("-").isdigit():
                out.append(int(part))
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
