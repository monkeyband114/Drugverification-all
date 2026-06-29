from datetime import date, timedelta
from pathlib import Path

import pytest

from app import create_app
from models import DrugRecord, DrugUnit, VerificationLog, db


@pytest.fixture()
def app(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}", "SECRET_KEY": "test", "QRCODE_DIR": str(tmp_path / "qrcodes")})
    yield app


def _live_unit_identifier(app):
    with app.app_context():
        unit = DrugUnit.query.join(DrugRecord).filter(DrugRecord.ExpiryDate >= date.today()).first()
        return unit.UniqueIdentifier


def test_public_pages_and_verification_logging(app):
    client = app.test_client()
    assert client.get("/verify").status_code == 200
    identifier = _live_unit_identifier(app)
    response = client.get(f"/verify/{identifier}")
    assert response.status_code == 200
    assert b"Authentic medicine" in response.data
    client.post("/verify", data={"batch_number": "DOES-NOT-EXIST"})
    with app.app_context():
        assert VerificationLog.query.count() == 2
        assert VerificationLog.query.order_by(VerificationLog.LogID.desc()).first().Result == "Not Registered"


def test_unit_qr_is_single_use(app):
    client = app.test_client()
    identifier = _live_unit_identifier(app)
    first = client.get(f"/verify/{identifier}")
    assert b"Authentic medicine" in first.data
    # A genuine unit can only be verified once; any re-scan is a suspected clone.
    second = client.get(f"/verify/{identifier}")
    assert b"Suspected counterfeit" in second.data
    third = client.get(f"/verify/{identifier}")
    assert b"Suspected counterfeit" in third.data
    with app.app_context():
        unit = DrugUnit.query.filter_by(UniqueIdentifier=identifier).first()
        assert unit.VerificationCount == 3
        assert unit.IsFlagged is True
        assert unit.FirstVerifiedAt is not None


def test_geolocation_recorded_on_reuse(app):
    app.config["COUNTRY_RESOLVER"] = lambda ip: {"1.1.1.1": "Narnia", "2.2.2.2": "Oz"}.get(ip)
    client = app.test_client()
    identifier = _live_unit_identifier(app)
    first = client.get(f"/verify/{identifier}", headers={"X-Forwarded-For": "1.1.1.1"})
    assert b"Authentic medicine" in first.data
    second = client.get(f"/verify/{identifier}", headers={"X-Forwarded-For": "2.2.2.2"})
    assert b"Suspected counterfeit" in second.data
    with app.app_context():
        unit = DrugUnit.query.filter_by(UniqueIdentifier=identifier).first()
        assert unit.IsFlagged is True
        assert unit.FirstVerifiedCountry == "Narnia"
        assert "Oz" in unit.FlagReason


def test_register_batch_creates_one_qr_per_unit(app):
    client = app.test_client()
    client.post("/manufacturer/login", data={"email": "maker@greenlife.test", "password": "Maker123!"})
    today = date.today()
    form = {"drug_name": "TestMed", "generic_name": "Testium", "batch_number": "GL-TEST-9999",
            "dosage_form": "Tablet", "strength": "100 mg", "manufacturer_address": "1 Test St",
            "manufacture_date": today.isoformat(), "expiry_date": (today + timedelta(days=365)).isoformat(),
            "quantity": "4"}
    qr_dir = Path(app.config["QRCODE_DIR"])
    expected = [qr_dir / f"GL-TEST-9999-{n}.png" for n in range(1, 5)]
    response = client.post("/manufacturer/drugs/new", data=form, follow_redirects=True)
    assert response.status_code == 200
    assert b"4 single-use QR codes" in response.data
    with app.app_context():
        drug = DrugRecord.query.filter_by(BatchNumber="GL-TEST-9999").first()
        assert drug.Quantity == 4
        assert DrugUnit.query.filter_by(DrugID=drug.DrugID).count() == 4
    assert all(path.exists() for path in expected)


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
