from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./meshmind.db"
    jwt_secret: str = ""
    cors_origins: str = "http://localhost:5173"
    bind_host: str = "127.0.0.1"
    bind_port: int = 8000
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

