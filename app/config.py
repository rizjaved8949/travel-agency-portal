import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database: defaults to local SQLite for zero-config local startup
    DATABASE_URL: str = "sqlite:///./portal_dev.db"

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    # Used for locally generated HS256 tokens; Supabase ES256 tokens use project JWKS.
    SUPABASE_JWT_SECRET: str = "local-dev-jwt-secret-change-in-production"
    SUPABASE_STORAGE_BUCKET: str = "candidate-documents"

    # Google OAuth & Sheets / Drive
    GOOGLE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_OAUTH_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_REFRESH_TOKEN: str = ""
    SHEET_ID: str = ""
    EMAIL_SHEET_ID: str = ""
    EMAIL_APPLICATIONS_SHEET_ID: str = ""
    DRIVE_ROOT_FOLDER_ID: str = ""
    EMAIL_DRIVE_ROOT_FOLDER_ID: str = ""

    # Email / SMTP / SendGrid
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    FROM_EMAIL: str = "agency@gmail.com"
    SENDGRID_API_KEY: str = ""

    # App
    AGENCY_NAME: str = "Geneva Overseas Agency"
    WHATSAPP_NUMBER: str = "+92 300 1234567"
    FRONTEND_URL: str = "http://localhost:5173"
    SYNC_INTERVAL_MINUTES: int = 5
    ENABLE_PERIODIC_SYNC: bool = False
    ENVIRONMENT: str = "development"

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production" or os.getenv("RENDER") == "true"

    @property
    def is_supabase_auth_configured(self) -> bool:
        return bool(
            self.SUPABASE_URL
            and self.SUPABASE_SERVICE_KEY
            and "yourproject.supabase.co" not in self.SUPABASE_URL
        )

    @property
    def is_google_configured(self) -> bool:
        return bool(
            self.GOOGLE_OAUTH_CLIENT_ID
            and self.GOOGLE_OAUTH_CLIENT_SECRET
            and self.GOOGLE_OAUTH_REFRESH_TOKEN
            and "your-google-oauth" not in self.GOOGLE_OAUTH_CLIENT_ID
        )


DEFAULT_COUNTRIES = [
    "United Arab Emirates",
    "Saudi Arabia",
    "Qatar",
    "Oman",
    "Bahrain",
    "Kuwait",
]


settings = Settings()
