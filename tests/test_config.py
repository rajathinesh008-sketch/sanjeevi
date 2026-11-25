from config import normalize_database_url


def test_postgres_url_is_normalized_for_sqlalchemy():
    assert (
        normalize_database_url("postgres://user:pass@localhost:5432/labdrop")
        == "postgresql://user:pass@localhost:5432/labdrop"
    )


def test_existing_postgresql_url_is_unchanged():
    url = "postgresql://user:pass@localhost:5432/labdrop"
    assert normalize_database_url(url) == url


def test_sqlite_url_is_unchanged():
    url = "sqlite:///instance/labdrop_permanent.db"
    assert normalize_database_url(url) == url
