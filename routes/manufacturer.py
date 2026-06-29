import io
import zipfile
from datetime import date, datetime, timedelta
from functools import wraps
from uuid import uuid4

from flask import Blueprint, current_app, flash, redirect, render_template, request, send_file, send_from_directory, session, url_for
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models import DrugRecord, DrugUnit, Manufacturer, db
from qrtools import build_units, qr_dir, save_unit_qr, unit_qr_path


manufacturer_bp = Blueprint("manufacturer", __name__)


def manufacturer_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("manufacturer_id"):
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("manufacturer.login"))
        return view(*args, **kwargs)
    return wrapped


@manufacturer_bp.route("/register", methods=["GET", "POST"])
def register_account():
    if request.method == "POST":
        company = request.form.get("company_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        address = request.form.get("address", "").strip()
        password = request.form.get("password", "")
        if not all((company, email, address, password)) or len(password) < 8:
            flash("Complete every field and use a password of at least 8 characters.", "danger")
        elif Manufacturer.query.filter_by(Email=email).first():
            flash("An account already exists for that email.", "danger")
        else:
            maker = Manufacturer(CompanyName=company, Email=email, Address=address, PasswordHash=generate_password_hash(password))
            db.session.add(maker)
            db.session.commit()
            flash("Account created. You can now sign in.", "success")
            return redirect(url_for("manufacturer.login"))
    return render_template("manufacturer/register_account.html")


@manufacturer_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        maker = Manufacturer.query.filter_by(Email=request.form.get("email", "").strip().lower()).first()
        if maker and check_password_hash(maker.PasswordHash, request.form.get("password", "")):
            session.clear()
            session["manufacturer_id"] = maker.ManufacturerID
            session["manufacturer_name"] = maker.CompanyName
            return redirect(url_for("manufacturer.dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("manufacturer/login.html")


@manufacturer_bp.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("manufacturer.login"))


@manufacturer_bp.get("/dashboard")
@manufacturer_required
def dashboard():
    drugs = DrugRecord.query.filter_by(ManufacturerID=session["manufacturer_id"]).order_by(DrugRecord.RegisteredAt.desc()).all()
    week_ago = datetime.now() - timedelta(days=7)
    return render_template("manufacturer/dashboard.html", drugs=drugs, today=date.today(), total=len(drugs), units_total=sum(d.Quantity for d in drugs), added_week=sum(d.RegisteredAt >= week_ago for d in drugs))


@manufacturer_bp.route("/drugs/new", methods=["GET", "POST"])
@manufacturer_required
def register_drug():
    maker = db.session.get(Manufacturer, session["manufacturer_id"])
    max_qty = current_app.config["MAX_BATCH_QUANTITY"]
    if request.method == "POST":
        try:
            made = date.fromisoformat(request.form.get("manufacture_date", ""))
            expiry = date.fromisoformat(request.form.get("expiry_date", ""))
        except ValueError:
            made = expiry = None
        try:
            quantity = int(request.form.get("quantity", ""))
        except ValueError:
            quantity = 0
        required = [request.form.get(k, "").strip() for k in ("drug_name", "generic_name", "batch_number", "dosage_form", "strength", "manufacturer_address")]
        if not made or not expiry or not all(required):
            flash("Please complete every required field with valid dates.", "danger")
        elif expiry <= made:
            flash("Expiry date must be after manufacture date.", "danger")
        elif not 1 <= quantity <= max_qty:
            flash(f"Enter how many units this batch contains (1 to {max_qty}).", "danger")
        else:
            maker.Address = request.form["manufacturer_address"].strip()
            drug = DrugRecord(ManufacturerID=maker.ManufacturerID, DrugName=request.form["drug_name"].strip(), GenericName=request.form["generic_name"].strip(), BatchNumber=request.form["batch_number"].strip().upper(), DosageForm=request.form["dosage_form"].strip(), Strength=request.form["strength"].strip(), ManufactureDate=made, ExpiryDate=expiry, Quantity=quantity, UniqueIdentifier=str(uuid4()))
            db.session.add(drug)
            try:
                db.session.flush()  # assign DrugID before serialising units
                units = build_units(drug, quantity)
                db.session.add_all(units)
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That batch number is already registered.", "danger")
            else:
                # One single-use QR code per unit in the batch.
                for unit in units:
                    save_unit_qr(unit)
                return redirect(url_for("manufacturer.qr_result", drug_id=drug.DrugID))
    return render_template("manufacturer/register_drug.html", maker=maker, max_qty=max_qty)


@manufacturer_bp.get("/drugs/<int:drug_id>/qr")
@manufacturer_required
def qr_result(drug_id):
    drug = DrugRecord.query.filter_by(DrugID=drug_id, ManufacturerID=session["manufacturer_id"]).first_or_404()
    units = DrugUnit.query.filter_by(DrugID=drug.DrugID).order_by(DrugUnit.SerialNumber).all()
    return render_template("manufacturer/qr_result.html", drug=drug, units=units)


@manufacturer_bp.get("/units/<int:unit_id>/qr/download")
@manufacturer_required
def download_unit_qr(unit_id):
    unit = DrugUnit.query.join(DrugRecord).filter(DrugUnit.UnitID == unit_id, DrugRecord.ManufacturerID == session["manufacturer_id"]).first_or_404()
    return send_from_directory(qr_dir(), unit.qr_filename, as_attachment=True)


@manufacturer_bp.get("/drugs/<int:drug_id>/qr/download")
@manufacturer_required
def download_batch_qr(drug_id):
    drug = DrugRecord.query.filter_by(DrugID=drug_id, ManufacturerID=session["manufacturer_id"]).first_or_404()
    units = DrugUnit.query.filter_by(DrugID=drug.DrugID).order_by(DrugUnit.SerialNumber).all()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for unit in units:
            path = unit_qr_path(unit)
            if path.exists():
                archive.write(path, arcname=unit.qr_filename)
    buffer.seek(0)
    return send_file(buffer, mimetype="application/zip", as_attachment=True, download_name=f"{drug.BatchNumber}-qrcodes.zip")

