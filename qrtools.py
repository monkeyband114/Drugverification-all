"""Helpers for generating per-unit verification QR codes."""

from pathlib import Path
from uuid import uuid4

import qrcode
from flask import current_app, url_for

from models import DrugUnit


def qr_dir():
    configured = current_app.config.get("QRCODE_DIR")
    path = Path(configured) if configured else Path(current_app.static_folder, "qrcodes")
    path.mkdir(parents=True, exist_ok=True)
    return path


def unit_qr_path(unit):
    return qr_dir() / unit.qr_filename


def verification_url(identifier, external=True):
    """URL a scanner lands on. Uses the live external URL inside a request, and
    falls back to the configured BASE_URL when none is available (startup)."""
    try:
        return url_for("public.verify_identifier", identifier=identifier, _external=external)
    except RuntimeError:
        return f"{current_app.config['BASE_URL'].rstrip('/')}/verify/{identifier}"


def save_unit_qr(unit):
    path = unit_qr_path(unit)
    qrcode.make(verification_url(unit.UniqueIdentifier)).save(path)
    return path


def build_units(drug, quantity):
    """Create ``quantity`` serialised units (serials 1..N) for a batch."""
    return [
        DrugUnit(DrugID=drug.DrugID, SerialNumber=serial, UniqueIdentifier=str(uuid4()))
        for serial in range(1, quantity + 1)
    ]
