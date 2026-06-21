from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import qrcode
from flask import Flask
from werkzeug.security import generate_password_hash

from config import Config
from models import DrugRecord, Manufacturer, db


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    from routes.admin import admin_bp
    from routes.manufacturer import manufacturer_bp
    from routes.public import public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(manufacturer_bp, url_prefix="/manufacturer")
    app.register_blueprint(admin_bp, url_prefix="/admin")

    Path(app.static_folder, "qrcodes").mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db.create_all()
        seed_database()
        ensure_qr_codes(app)

    return app


def seed_database():
    if Manufacturer.query.first():
        return
    makers = [
        Manufacturer(CompanyName="GreenLife Pharmaceuticals", Email="maker@greenlife.test", PasswordHash=generate_password_hash("Maker123!"), Address="12 Health Avenue, Lagos"),
        Manufacturer(CompanyName="NovaMed Industries", Email="quality@novamed.test", PasswordHash=generate_password_hash("Maker123!"), Address="8 Science Road, Abuja"),
    ]
    db.session.add_all(makers)
    db.session.flush()
    today = date.today()
    samples = [
        (makers[0], "Paracetamol", "Acetaminophen", "GL-PAR-1001", "Tablet", "500 mg", -180, 365),
        (makers[0], "AmoxilCare", "Amoxicillin", "GL-AMX-1002", "Capsule", "250 mg", -300, 45),
        (makers[0], "CoughEase", "Dextromethorphan", "GL-COU-1003", "Syrup", "15 mg/5 ml", -500, -10),
        (makers[1], "VitaPlus C", "Ascorbic acid", "NM-VIT-2001", "Tablet", "1000 mg", -90, 600),
        (makers[1], "Ibuprofen Relief", "Ibuprofen", "NM-IBU-2002", "Tablet", "400 mg", -200, 160),
        (makers[1], "AllerFree", "Cetirizine", "NM-ALL-2003", "Tablet", "10 mg", -120, 80),
    ]
    for maker, name, generic, batch, form, strength, made_delta, expiry_delta in samples:
        db.session.add(DrugRecord(
            ManufacturerID=maker.ManufacturerID, DrugName=name, GenericName=generic,
            BatchNumber=batch, DosageForm=form, Strength=strength,
            ManufactureDate=today + timedelta(days=made_delta),
            ExpiryDate=today + timedelta(days=expiry_delta), UniqueIdentifier=str(uuid4()),
        ))
    db.session.commit()


def ensure_qr_codes(app):
    """Create QR assets for seeded rows and restore any missing generated asset."""
    qr_dir = Path(app.static_folder, "qrcodes")
    for drug in DrugRecord.query.all():
        target = qr_dir / f"{drug.BatchNumber}.png"
        if not target.exists():
            qrcode.make(f"http://127.0.0.1:5000/verify/{drug.UniqueIdentifier}").save(target)


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
