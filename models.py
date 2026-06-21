from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Manufacturer(db.Model):
    __tablename__ = "Manufacturers"

    ManufacturerID = db.Column(db.Integer, primary_key=True)
    CompanyName = db.Column(db.String(160), nullable=False)
    Email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    PasswordHash = db.Column(db.String(255), nullable=False)
    Address = db.Column(db.Text, nullable=False)
    RegisteredAt = db.Column(db.DateTime, nullable=False, default=utcnow)
    drugs = db.relationship("DrugRecord", back_populates="manufacturer", lazy=True)


class DrugRecord(db.Model):
    __tablename__ = "Drug_Records"

    DrugID = db.Column(db.Integer, primary_key=True)
    ManufacturerID = db.Column(
        db.Integer, db.ForeignKey("Manufacturers.ManufacturerID"), nullable=False
    )
    DrugName = db.Column(db.String(160), nullable=False, index=True)
    GenericName = db.Column(db.String(160), nullable=False)
    BatchNumber = db.Column(db.String(100), unique=True, nullable=False, index=True)
    DosageForm = db.Column(db.String(80), nullable=False)
    Strength = db.Column(db.String(80), nullable=False)
    ManufactureDate = db.Column(db.Date, nullable=False)
    ExpiryDate = db.Column(db.Date, nullable=False, index=True)
    UniqueIdentifier = db.Column(db.String(36), unique=True, nullable=False, index=True)
    RegisteredAt = db.Column(db.DateTime, nullable=False, default=utcnow)
    manufacturer = db.relationship("Manufacturer", back_populates="drugs")
    logs = db.relationship("VerificationLog", back_populates="drug", lazy=True)


class VerificationLog(db.Model):
    __tablename__ = "Verification_Log"

    LogID = db.Column(db.Integer, primary_key=True)
    QueriedIdentifier = db.Column(db.String(500), nullable=False)
    DrugID = db.Column(db.Integer, db.ForeignKey("Drug_Records.DrugID"), nullable=True)
    Result = db.Column(db.String(30), nullable=False)
    Timestamp = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    UserAgent = db.Column(db.Text, nullable=True)
    drug = db.relationship("DrugRecord", back_populates="logs")

