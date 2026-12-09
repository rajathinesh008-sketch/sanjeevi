from config import normalize_database_url


def test_postgres_url_is_normalized_to_installed_psycopg_driver():
    assert (
        normalize_database_url("postgres://user:pass@localhost:5432/labdrop")
        == "postgresql+psycopg://user:pass@localhost:5432/labdrop"
    )


def test_postgresql_url_uses_installed_psycopg_driver():
    assert (
        normalize_database_url("postgresql://user:pass@localhost:5432/labdrop")
        == "postgresql+psycopg://user:pass@localhost:5432/labdrop"
    )


def test_explicit_psycopg_url_is_unchanged():
    url = "postgresql+psycopg://user:pass@localhost:5432/labdrop"
    assert normalize_database_url(url) == url


def test_sqlite_url_is_unchanged():
    url = "sqlite:///instance/labdrop_permanent.db"
    assert normalize_database_url(url) == url
