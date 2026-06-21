from datetime import date, timedelta

import pytest

from app import create_app
from models import DrugRecord, VerificationLog, db


@pytest.fixture()
def app(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}", "SECRET_KEY": "test"})
    yield app


def test_public_pages_and_verification_logging(app):
    client = app.test_client()
    assert client.get("/verify").status_code == 200
    with app.app_context():
        drug = DrugRecord.query.filter(DrugRecord.ExpiryDate >= date.today()).first()
        identifier = drug.UniqueIdentifier
    response = client.get(f"/verify/{identifier}")
    assert response.status_code == 200
    assert b"Authentic medicine" in response.data
    client.post("/verify", data={"batch_number": "DOES-NOT-EXIST"})
    with app.app_context():
        assert VerificationLog.query.count() == 2
        assert VerificationLog.query.order_by(VerificationLog.LogID.desc()).first().Result == "Not Registered"


def test_protected_pages_redirect(app):
    client = app.test_client()
    assert client.get("/manufacturer/dashboard").status_code == 302
    assert client.get("/admin/dashboard").status_code == 302


def test_seed_logins_render_dashboards(app):
    client = app.test_client()
    response = client.post("/manufacturer/login", data={"email": "maker@greenlife.test", "password": "Maker123!"}, follow_redirects=True)
    assert response.status_code == 200
    assert b"Registered batches" in response.data
    client.get("/manufacturer/logout")
    response = client.post("/admin/login", data={"email": "admin@drugverify.local", "password": "Admin123!"}, follow_redirects=True)
    assert response.status_code == 200
    assert b"Drug records" in response.data
    assert client.get("/admin/logs").status_code == 200
