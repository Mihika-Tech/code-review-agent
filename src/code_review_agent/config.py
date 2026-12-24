from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """All configuration for the agent, loaded from the .env file"""

    model_config = SettingsConfigDict(env_file=".env")

    llm_api_key: SecretStr
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = "gemini-3.5-flash"
    github_webhook_secret: SecretStr | None = None

