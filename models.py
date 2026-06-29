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
    # Number of physical units produced in this batch. Each unit is serialised
    # individually below so it can carry its own single-use QR code.
    Quantity = db.Column(db.Integer, nullable=False, default=1)
    RegisteredAt = db.Column(db.DateTime, nullable=False, default=utcnow)

    manufacturer = db.relationship("Manufacturer", back_populates="drugs")
    units = db.relationship("DrugUnit", back_populates="drug", lazy=True, cascade="all, delete-orphan")
    logs = db.relationship("VerificationLog", back_populates="drug", lazy=True)


class DrugUnit(db.Model):
    """A single physical pack within a batch.

    Each unit carries its own unique identifier and QR code. A genuine unit is
    expected to be verified exactly once (when the consumer opens it), so the
    first scan is trusted and any later scan of the same identifier is treated
    as a copied/cloned code rather than authentic.
    """

    __tablename__ = "Drug_Units"

    UnitID = db.Column(db.Integer, primary_key=True)
    DrugID = db.Column(db.Integer, db.ForeignKey("Drug_Records.DrugID"), nullable=False, index=True)
    SerialNumber = db.Column(db.Integer, nullable=False)
    UniqueIdentifier = db.Column(db.String(36), unique=True, nullable=False, index=True)

    # Single-use verification tracking.
    VerificationCount = db.Column(db.Integer, nullable=False, default=0)
    FirstVerifiedAt = db.Column(db.DateTime, nullable=True)
    FirstVerifiedCountry = db.Column(db.String(80), nullable=True)
    IsFlagged = db.Column(db.Boolean, nullable=False, default=False)
    FlagReason = db.Column(db.String(255), nullable=True)

    drug = db.relationship("DrugRecord", back_populates="units")

    __table_args__ = (db.UniqueConstraint("DrugID", "SerialNumber", name="uq_unit_serial"),)

    @property
    def qr_filename(self):
        return f"{self.drug.BatchNumber}-{self.SerialNumber}.png"


class VerificationLog(db.Model):
    __tablename__ = "Verification_Log"

    LogID = db.Column(db.Integer, primary_key=True)
    QueriedIdentifier = db.Column(db.String(500), nullable=False)
    DrugID = db.Column(db.Integer, db.ForeignKey("Drug_Records.DrugID"), nullable=True)
    UnitID = db.Column(db.Integer, db.ForeignKey("Drug_Units.UnitID"), nullable=True)
    Result = db.Column(db.String(30), nullable=False)
    Timestamp = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    UserAgent = db.Column(db.Text, nullable=True)
    IPAddress = db.Column(db.String(64), nullable=True)
    Country = db.Column(db.String(80), nullable=True)
    drug = db.relationship("DrugRecord", back_populates="logs")
    unit = db.relationship("DrugUnit")

