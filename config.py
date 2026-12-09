import os
import warnings
from pathlib import Path

from dotenv import load_dotenv

basedir = Path(__file__).resolve().parent

# Local development variables (e.g. DATABASE_URL) live here; real environment
# variables always take precedence.
load_dotenv(basedir / ".env.development.local", override=False)


def normalize_database_url(url: str) -> str:
    """Return a SQLAlchemy-compatible database URL.

    Providers hand out ``postgres://`` or ``postgresql://`` URLs, but a bare
    ``postgresql://`` scheme makes SQLAlchemy load psycopg2, which is not
    installed. Point both at the bundled psycopg 3 driver instead.
    """
    if not url:
        return url
    cleaned = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if cleaned.startswith(prefix):
            return "postgresql+psycopg://" + cleaned[len(prefix) :]
    return cleaned


class Config:
    """Base configuration for LabDrop."""

    # Secret key used to sign the Flask session cookie and CSRF tokens.
    SECRET_KEY = os.environ.get("SECRET_KEY", "labdrop-dev-secret-key-change-me-in-production")

    # Permanent database connection. Defaults to a local SQLite file inside
    # the instance folder. In production set DATABASE_URL to a PostgreSQL URL,
    # e.g. postgresql://user:password@host:5432/labdrop
    default_sqlite_path = str(basedir / "instance" / "labdrop_permanent.db")
    _configured_url = normalize_database_url(os.environ.get("DATABASE_URL") or "")
    if _configured_url and not _configured_url.startswith(("postgresql+psycopg://", "sqlite:")):
        warnings.warn(
            "DATABASE_URL is not a Postgres connection string (expected "
            "postgresql://...); falling back to local SQLite. For Neon, copy the "
            "connection string from Dashboard > Connect, not the Data API URL.",
            stacklevel=1,
        )
        _configured_url = ""
    SQLALCHEMY_DATABASE_URI = _configured_url or "sqlite:///" + default_sqlite_path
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
    # The dev server (`flask run --debug`) is typically viewed inside a
    # cross-site iframe (e.g. the v0 preview), where Lax cookies are dropped
    # and login/CSRF fail. Debug therefore defaults to SameSite=None, which
    # browsers only accept with Secure. Override with SESSION_COOKIE_SAMESITE.
    _debug = os.environ.get("FLASK_DEBUG", "").lower() in {"1", "true", "yes", "on"}
    _cookie_samesite = (
        os.environ.get("SESSION_COOKIE_SAMESITE") or ("None" if _debug else "Lax")
    ).strip().capitalize()
    if _cookie_samesite not in {"Lax", "Strict", "None"}:
        _cookie_samesite = "Lax"
    _cookie_secure = (
        _cookie_samesite == "None"
        or os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = _cookie_samesite
    SESSION_COOKIE_SECURE = _cookie_secure
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = _cookie_samesite
    REMEMBER_COOKIE_SECURE = _cookie_secure


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
