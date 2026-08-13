import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./library.db")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "change-me")
    OPENAI_API_KEY: str = os.getenv("sk-3f7be39214304906ab0552b3846d732a", "")
    AI_MODEL: str = "gpt-4o-mini"
    LOAN_PERIOD_DAYS: int = 14
    FINE_PER_DAY: float = 0.5

    # If true, unhandled-exception responses include the raw error message.
    # Keep this off outside local development to avoid leaking internals.
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Comma-separated list of allowed CORS origins, or "*" for all (dev default).
    ALLOWED_ORIGINS: str = os.getenv("ALLOWED_ORIGINS", "*")

settings = Settings()
