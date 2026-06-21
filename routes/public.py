from datetime import date
from urllib.parse import urlparse

from flask import Blueprint, redirect, render_template, request, url_for

from models import DrugRecord, VerificationLog, db


public_bp = Blueprint("public", __name__)


def run_verification(raw_identifier, lookup_by_batch=False):
    raw_identifier = (raw_identifier or "").strip()
    drug = DrugRecord.query.filter_by(BatchNumber=raw_identifier.upper()).first() if lookup_by_batch else DrugRecord.query.filter_by(UniqueIdentifier=raw_identifier).first()
    if not drug:
        result = "Not Registered"
    elif date.today() > drug.ExpiryDate:
        result = "Expired"
    else:
        result = "Authentic"
    log = VerificationLog(QueriedIdentifier=raw_identifier or "(empty)", DrugID=drug.DrugID if drug else None, Result=result, UserAgent=request.user_agent.string[:1000])
    db.session.add(log)
    db.session.commit()
    return render_template("public/result.html", drug=drug, result=result, log=log, queried=raw_identifier)


@public_bp.route("/", methods=["GET", "POST"])
@public_bp.route("/verify", methods=["GET", "POST"])
def verify():
    if request.method == "POST":
        return run_verification(request.form.get("batch_number"), lookup_by_batch=True)
    return render_template("public/verify.html")


@public_bp.get("/verify/<path:identifier>")
def verify_identifier(identifier):
    # Scanner libraries may return a full verification URL; normalize it safely.
    if identifier.startswith(("http://", "https://")):
        identifier = urlparse(identifier).path.rsplit("/", 1)[-1]
    return run_verification(identifier)


@public_bp.get("/scan")
def scan_redirect():
    scanned = request.args.get("value", "")
    if scanned.startswith(("http://", "https://")):
        scanned = urlparse(scanned).path.rsplit("/", 1)[-1]
    return redirect(url_for("public.verify_identifier", identifier=scanned))

