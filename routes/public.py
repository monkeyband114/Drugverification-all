from datetime import date
from urllib.parse import urlparse

from flask import Blueprint, redirect, render_template, request, url_for

import security
from models import DrugRecord, DrugUnit, VerificationLog, db


public_bp = Blueprint("public", __name__)


def verify_unit(raw_identifier):
    """Verify a scanned per-unit QR identifier with single-use enforcement."""
    ip = security.client_ip()
    unit = DrugUnit.query.filter_by(UniqueIdentifier=raw_identifier).first()
    drug = unit.drug if unit else None
    detail = country = None
    if not unit:
        result = security.NOT_REGISTERED
    elif date.today() > drug.ExpiryDate:
        result = security.EXPIRED
    else:
        # First scan of this unit is trusted; any later scan is a copied code.
        result, country, detail = security.evaluate(unit, ip)
    return _log_and_render(raw_identifier, drug, unit, result, ip, country, detail)


def verify_batch(raw_identifier):
    """Manual batch-number lookup. A batch number is shared by every unit, so it
    cannot offer single-use protection - it only confirms the batch exists and
    is in date, and advises scanning the unit QR code for true authentication."""
    ip = security.client_ip()
    drug = DrugRecord.query.filter_by(BatchNumber=raw_identifier.upper()).first()
    detail = None
    if not drug:
        result = security.NOT_REGISTERED
    elif date.today() > drug.ExpiryDate:
        result = security.EXPIRED
    else:
        result = security.AUTHENTIC
        detail = "Batch is registered and in date. Scan the unit's QR code for single-use authentication."
    return _log_and_render(raw_identifier, drug, None, result, ip, None, detail, batch_only=True)


def _log_and_render(raw_identifier, drug, unit, result, ip, country, detail, batch_only=False):
    log = VerificationLog(QueriedIdentifier=raw_identifier or "(empty)", DrugID=drug.DrugID if drug else None, UnitID=unit.UnitID if unit else None, Result=result, UserAgent=request.user_agent.string[:1000], IPAddress=ip or None, Country=country)
    db.session.add(log)
    db.session.commit()
    return render_template("public/result.html", drug=drug, unit=unit, result=result, log=log, queried=raw_identifier, detail=detail, batch_only=batch_only)


@public_bp.route("/", methods=["GET", "POST"])
@public_bp.route("/verify", methods=["GET", "POST"])
def verify():
    if request.method == "POST":
        return verify_batch((request.form.get("batch_number") or "").strip())
    return render_template("public/verify.html")


@public_bp.get("/verify/<path:identifier>")
def verify_identifier(identifier):
    # Scanner libraries may return a full verification URL; normalize it safely.
    if identifier.startswith(("http://", "https://")):
        identifier = urlparse(identifier).path.rsplit("/", 1)[-1]
    return verify_unit(identifier.strip())


@public_bp.get("/scan")
def scan_redirect():
    scanned = request.args.get("value", "")
    if scanned.startswith(("http://", "https://")):
        scanned = urlparse(scanned).path.rsplit("/", 1)[-1]
    return redirect(url_for("public.verify_identifier", identifier=scanned))

