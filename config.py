import os
from pathlib import Path

basedir = Path(__file__).resolve().parent


def normalize_database_url(url: str) -> str:
    """Return a SQLAlchemy-compatible database URL.

    Heroku (and some other providers) still hand out ``postgres://`` URLs,
    while SQLAlchemy 2.x requires the ``postgresql://`` scheme.
    """
    if not url:
        return url
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://") :]
    return cleaned


class Config:
    """Base configuration for LabDrop."""

    # Secret key used to sign the Flask session cookie and CSRF tokens.
    SECRET_KEY = os.environ.get("SECRET_KEY", "labdrop-dev-secret-key-change-me-in-production")

    # Permanent database connection. Defaults to a local SQLite file inside
    # the instance folder. In production set DATABASE_URL to a PostgreSQL URL,
    # e.g. postgresql://user:password@host:5432/labdrop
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
