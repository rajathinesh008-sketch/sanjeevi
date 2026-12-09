from config import normalize_database_url


def test_postgres_url_uses_psycopg3_driver():
    assert (
        normalize_database_url("postgres://user:pass@localhost:5432/labdrop")
        == "postgresql+psycopg://user:pass@localhost:5432/labdrop"
    )


def test_postgresql_url_uses_psycopg3_driver():
    assert (
        normalize_database_url(
            "postgresql://user:pass@host/db?sslmode=require&channel_binding=require"
        )
        == "postgresql+psycopg://user:pass@host/db?sslmode=require&channel_binding=require"
    )


def test_explicit_driver_url_is_unchanged():
    url = "postgresql+psycopg://user:pass@localhost:5432/labdrop"
    assert normalize_database_url(url) == url


def test_sqlite_url_is_unchanged():
    url = "sqlite:///instance/labdrop_permanent.db"
    assert normalize_database_url(url) == url
