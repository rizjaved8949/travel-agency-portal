from app.whatsapp.config import _database_url


def test_production_ignores_sqlite_whatsapp_database(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://portal:secret@localhost/portal")
    monkeypatch.setenv("WHATSAPP_DATABASE_URL", "sqlite:////data/whatsapp.db")

    assert _database_url() == "postgresql://portal:secret@localhost/portal"


def test_production_keeps_separate_postgres_whatsapp_database(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://portal:secret@localhost/portal")
    monkeypatch.setenv("WHATSAPP_DATABASE_URL", "postgresql://bot:secret@localhost/bot")

    assert _database_url() == "postgresql://bot:secret@localhost/bot"


def test_render_ignores_sqlite_even_without_environment_setting(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql://portal:secret@localhost/portal")
    monkeypatch.setenv("WHATSAPP_DATABASE_URL", "sqlite:////data/whatsapp.db")

    assert _database_url() == "postgresql://portal:secret@localhost/portal"
