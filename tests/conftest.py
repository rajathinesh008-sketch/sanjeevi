import pytest

from app import create_app
from models import db


@pytest.fixture
def app(tmp_path):
    upload_folder = tmp_path / "uploads"
    app = create_app(
        {
            "TESTING": True,
            "DEBUG": False,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "WTF_CSRF_ENABLED": False,
            "WTF_CSRF_CHECK_DEFAULT": False,
            "SESSION_COOKIE_SECURE": False,
            "UPLOAD_FOLDER": str(upload_folder),
            "MAX_CONTENT_LENGTH": 20971520,
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
