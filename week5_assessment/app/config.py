from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    api_keys: str = "local-demo-key"
    cors_origins: str = "http://localhost:3000,http://localhost:5500"
    database_path: str = "chat_service.db"
    max_input_tokens: int = 4000
    max_output_tokens: int = 1000
    history_token_budget: int = 3000
    system_token_budget: int = 500
    max_requests_per_day: int = 100
    input_cost_per_million: float = 0.30
    output_cost_per_million: float = 2.50
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

@lru_cache
def get_settings() -> Settings:
    return Settings()
