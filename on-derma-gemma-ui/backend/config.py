from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    makeup_data_path: str = ""
    skincare_data_path: str = ""
    storage_path: Path = ROOT / "storage"
    processed_path: Path = ROOT / "data/processed"
    model_path: str = "models/gemma-4-12B-it-4bit"
    fallback_model_path: str = "models/gemma-4-12B-it-4bit"
    embedding_model: str = "jhgan/ko-sroberta-multitask"
    adapter_path: str = ""
    ai_enabled: bool = False
    cli_enabled: bool = True
    cli_provider: str = 'auto'
    cli_command: str = ''
    cli_timeout: int = 45
    gemini_enabled: bool = False
    gemini_api_key: str = ''
    gemini_model: str = 'gemini-3.8-flash'
    secure_cookies: bool = False
    email_auth_enabled: bool = True
    oauth_base_url: str = 'http://127.0.0.1:8010'
    frontend_base_url: str = ''
    kakao_client_id: str = ''
    kakao_client_secret: str = ''
    naver_client_id: str = ''
    naver_client_secret: str = ''
    google_client_id: str = ''
    google_client_secret: str = ''

    def resolved(self, path: Path) -> Path:
        return path if path.is_absolute() else ROOT / path


settings = Settings()
