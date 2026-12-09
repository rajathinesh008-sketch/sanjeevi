import os
from pathlib import Path

basedir = Path(__file__).resolve().parent


def normalize_database_url(url: str) -> str:
    """Return a SQLAlchemy-compatible database URL.

    Heroku and some providers use ``postgres://``; SQLAlchemy's default
    PostgreSQL driver is psycopg2, while this project installs psycopg 3.
    Normalize PostgreSQL URLs to the installed psycopg 3 dialect.
    """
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

    # Secret key used to sign the Flask session cookie and CSRF tokens.
    SECRET_KEY = os.environ.get("SECRET_KEY", "labdrop-dev-secret-key-change-me-in-production")

    # DATABASE_URL selects the persistent production database (for example,
    # Neon PostgreSQL). Without it, local development uses a persistent SQLite
    # file inside the instance folder.
    default_sqlite_path = str(basedir / "instance" / "labdrop_permanent.db")
    SQLALCHEMY_DATABASE_URI = normalize_database_url(
        os.environ.get("DATABASE_URL") or "sqlite:///" + default_sqlite_path
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    if str(SQLALCHEMY_DATABASE_URI).startswith("sqlite"):
        # SQLAlchemy / SQLite requires this option for Flask-SQLAlchemy.
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {"check_same_thread": False}

    # Persistent folder where uploaded assignment files are stored.
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or str(basedir / "uploads")

    # Maximum accepted upload size (default 20 MB).
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", str(20 * 1024 * 1024)))

    # CSRF protection (Flask-WTF).
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None

    # Secure session cookies.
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
