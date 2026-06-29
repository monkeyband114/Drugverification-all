from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from flask import Flask
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash

from config import Config
from models import DrugRecord, DrugUnit, Manufacturer, db
from qrtools import build_units, save_unit_qr, unit_qr_path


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
        ensure_schema()
        seed_database()
        backfill_units()
        ensure_qr_codes()

    return app


# Columns added for the per-unit single-use QR redesign. db.create_all() creates
# the new Drug_Units table but never alters existing tables, so for an
# already-seeded SQLite database we add any missing columns in place (SQLite
# supports ADD COLUMN) without dropping data.
NEW_COLUMNS = {
    "Drug_Records": {
        "Quantity": "INTEGER NOT NULL DEFAULT 1",
    },
    "Verification_Log": {
        "IPAddress": "VARCHAR(64)",
        "Country": "VARCHAR(80)",
        "UnitID": "INTEGER",
    },
}


def ensure_schema():
    inspector = inspect(db.engine)
    for table, columns in NEW_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {col["name"] for col in inspector.get_columns(table)}
        for name, ddl in columns.items():
            if name not in existing:
                db.session.execute(text(f'ALTER TABLE "{table}" ADD COLUMN {name} {ddl}'))
    db.session.commit()


def backfill_units():
    """Give any batch that predates per-unit serialisation its units.

    Legacy batches carried a single batch-level identifier and QR code, so we
    create one unit (serial 1) that reuses that identifier - existing printed QR
    codes keep resolving - and align Quantity to the number of units."""
    pending = DrugRecord.query.filter(~DrugRecord.units.any()).all()
    for drug in pending:
        quantity = drug.Quantity or 1
        if quantity <= 1:
            db.session.add(DrugUnit(DrugID=drug.DrugID, SerialNumber=1, UniqueIdentifier=drug.UniqueIdentifier))
            drug.Quantity = 1
        else:
            db.session.add_all(build_units(drug, quantity))
    if pending:
        db.session.commit()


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
        (makers[0], "Paracetamol", "Acetaminophen", "GL-PAR-1001", "Tablet", "500 mg", -180, 365, 10),
        (makers[0], "AmoxilCare", "Amoxicillin", "GL-AMX-1002", "Capsule", "250 mg", -300, 45, 5),
        (makers[0], "CoughEase", "Dextromethorphan", "GL-COU-1003", "Syrup", "15 mg/5 ml", -500, -10, 8),
        (makers[1], "VitaPlus C", "Ascorbic acid", "NM-VIT-2001", "Tablet", "1000 mg", -90, 600, 20),
        (makers[1], "Ibuprofen Relief", "Ibuprofen", "NM-IBU-2002", "Tablet", "400 mg", -200, 160, 15),
        (makers[1], "AllerFree", "Cetirizine", "NM-ALL-2003", "Tablet", "10 mg", -120, 80, 12),
    ]
    for maker, name, generic, batch, form, strength, made_delta, expiry_delta, quantity in samples:
        drug = DrugRecord(
            ManufacturerID=maker.ManufacturerID, DrugName=name, GenericName=generic,
            BatchNumber=batch, DosageForm=form, Strength=strength,
            ManufactureDate=today + timedelta(days=made_delta),
            ExpiryDate=today + timedelta(days=expiry_delta), UniqueIdentifier=str(uuid4()),
            Quantity=quantity,
        )
        db.session.add(drug)
        db.session.flush()
        db.session.add_all(build_units(drug, quantity))
    db.session.commit()


def ensure_qr_codes():
    """Generate any missing per-unit QR asset (e.g. for backfilled units)."""
    for unit in DrugUnit.query.all():
        if not unit_qr_path(unit).exists():
            save_unit_qr(unit)


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
