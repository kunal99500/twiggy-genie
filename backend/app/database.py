from os import getenv

from pydantic import EmailStr, SecretStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "/etc/secrets/twiggy.env"),
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
    )

    brevo_api_key: SecretStr | None = None
    brevo_sender: EmailStr | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    secure_cookies: bool = True
    serve_frontend: bool = False

    db_host: str
    db_user: str
    db_password: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    mcp_base_url: str = getenv("RENDER_EXTERNAL_URL", "http://127.0.0.1:8000")
    persist_chat: bool = False
    ai_provider: str = "openai"
    openai_api_key: SecretStr | None = None
    geoapify_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-luna"


settings = Settings()

url = URL.create(
    "postgresql+psycopg",
    host=settings.db_host,
    port=5432,
    database="postgres",
    username=settings.db_user,
    password=settings.db_password.get_secret_value(),
)

engine = create_engine(
    url,
    pool_pre_ping=True,
    connect_args={
        "sslmode": "require",
        "connect_timeout": 5,
    },
)


def get_db():
    with Session(engine) as db:
        yield db
