import os
from pathlib import Path

basedir = Path(__file__).resolve().parent


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to the installed psycopg 3 dialect."""
    if not url:
        return url
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Config:
    """Base configuration for LabDrop."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "labdrop-dev-secret-key-change-me-in-production")

    database_url = os.environ.get("DATABASE_URL")
    if os.environ.get("VERCEL") and not database_url:
        raise RuntimeError(
            "DATABASE_URL is required on Vercel. Configure a Neon PostgreSQL connection string."
        )

    # SQLite is convenient locally; hosted Vercel deployments must use a
    # persistent PostgreSQL service such as Neon.
    default_sqlite_path = str(basedir / "instance" / "labdrop_permanent.db")
    SQLALCHEMY_DATABASE_URI = normalize_database_url(
        database_url or "sqlite:///" + default_sqlite_path
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    if str(SQLALCHEMY_DATABASE_URI).startswith("sqlite"):
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {"check_same_thread": False}

    # Vercel's function filesystem is ephemeral; /tmp is writable but is not a
    # durable upload store. Use external object storage for production uploads.
    default_upload_folder = "/tmp/labdrop-uploads" if os.environ.get("VERCEL") else str(basedir / "uploads")
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or default_upload_folder

    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", str(20 * 1024 * 1024)))
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
