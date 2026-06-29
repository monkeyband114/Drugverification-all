import csv
import io
from datetime import date, datetime, time, timedelta
from functools import wraps

from flask import Blueprint, Response, current_app, flash, redirect, render_template, request, session, url_for
from sqlalchemy import or_

from models import DrugRecord, DrugUnit, Manufacturer, VerificationLog, db


admin_bp = Blueprint("admin", __name__)


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin.login"))
        return view(*args, **kwargs)
    return wrapped


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST" and request.form.get("email", "").lower() == current_app.config["ADMIN_EMAIL"].lower() and request.form.get("password") == current_app.config["ADMIN_PASSWORD"]:
        session.clear(); session["is_admin"] = True
        return redirect(url_for("admin.dashboard"))
    if request.method == "POST": flash("Invalid administrator credentials.", "danger")
    return render_template("admin/login.html")


@admin_bp.get("/logout")
def logout():
    session.clear(); return redirect(url_for("admin.login"))


def drug_query():
    query = DrugRecord.query.join(Manufacturer)
    q = request.args.get("q", "").strip()
    maker = request.args.get("manufacturer", "")
    status = request.args.get("status", "")
    today = date.today(); soon = today + timedelta(days=90)
    if q: query = query.filter(or_(DrugRecord.DrugName.ilike(f"%{q}%"), DrugRecord.BatchNumber.ilike(f"%{q}%")))
    if maker: query = query.filter(DrugRecord.ManufacturerID == maker)
    if status == "authentic": query = query.filter(DrugRecord.ExpiryDate > soon)
    elif status == "expiring": query = query.filter(DrugRecord.ExpiryDate >= today, DrugRecord.ExpiryDate <= soon)
    elif status == "expired": query = query.filter(DrugRecord.ExpiryDate < today)
    return query.order_by(DrugRecord.RegisteredAt.desc())


@admin_bp.get("/")
@admin_bp.get("/dashboard")
@admin_bp.get("/drugs")
@admin_required
def dashboard():
    drugs = drug_query().all(); all_drugs = DrugRecord.query.all(); today = date.today(); soon = today + timedelta(days=90)
    kpis = {"total": len(all_drugs), "authentic": sum(d.ExpiryDate >= today for d in all_drugs), "expiring": sum(today <= d.ExpiryDate <= soon for d in all_drugs), "expired": sum(d.ExpiryDate < today for d in all_drugs), "flagged": DrugUnit.query.filter_by(IsFlagged=True).count()}
    return render_template("admin/dashboard.html", drugs=drugs, makers=Manufacturer.query.order_by(Manufacturer.CompanyName).all(), kpis=kpis, today=today, soon=soon)


@admin_bp.get("/drugs.csv")
@admin_required
def drugs_csv():
    rows = [["Drug ID", "Drug Name", "Generic Name", "Batch Number", "Manufacturer", "Expiry Date"]]
    rows += [[d.DrugID, d.DrugName, d.GenericName, d.BatchNumber, d.manufacturer.CompanyName, d.ExpiryDate.isoformat()] for d in drug_query().all()]
    return csv_response(rows, "drug-records.csv")


def filtered_logs():
    query = VerificationLog.query
    result = request.args.get("result", "")
    if result: query = query.filter_by(Result=result)
    for key, op in (("start", ">="), ("end", "<=")):
        value = request.args.get(key)
        if value:
            try:
                day = date.fromisoformat(value)
                boundary = datetime.combine(day, time.min if key == "start" else time.max)
                query = query.filter(VerificationLog.Timestamp >= boundary) if op == ">=" else query.filter(VerificationLog.Timestamp <= boundary)
            except ValueError: pass
    return query.order_by(VerificationLog.Timestamp.desc())


@admin_bp.get("/logs")
@admin_required
def logs():
    start_today = datetime.combine(date.today(), time.min)
    return render_template("admin/verification_log.html", logs=filtered_logs().all(), total_today=VerificationLog.query.filter(VerificationLog.Timestamp >= start_today).count())


@admin_bp.get("/logs.csv")
@admin_required
def logs_csv():
    rows = [["Log ID", "Timestamp", "Queried Identifier", "Drug Name", "Result", "IP Address", "Country", "User Agent"]]
    rows += [[x.LogID, x.Timestamp.isoformat(), x.QueriedIdentifier, x.drug.DrugName if x.drug else "", x.Result, x.IPAddress or "", x.Country or "", x.UserAgent] for x in filtered_logs().all()]
    return csv_response(rows, "verification-log.csv")


def csv_response(rows, filename):
    output = io.StringIO(); csv.writer(output).writerows(rows)
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={filename}"})
