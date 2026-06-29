"""Anti-cloning verification logic.

The original system equated "a record exists" with "the drug is authentic". That
is unsafe: a counterfeiter who photographs a genuine QR code can reprint it on
thousands of fake packs, and every one of them would look authentic.

The system now serialises every physical unit in a batch (see
:class:`models.DrugUnit`) and gives each its own QR code. This module enforces a
**single-use** rule per unit, hardened with geolocation anomaly detection:

* One-time verification token - a unit's identifier is trusted on its first scan
  only. Any later scan of the same identifier means the QR code was copied, so
  the unit is flagged and reported as suspected counterfeit.
* Geolocation anomaly detection - a single pack cannot be opened in two
  countries, so a re-scan from a different country is recorded as extra evidence.

The functions here mutate the :class:`DrugUnit` (counter / flag) but leave the
``db.session`` commit to the caller, which also writes the verification log.
"""

import ipaddress
import json
from urllib.request import urlopen

from flask import current_app, request

from models import utcnow


# Result codes returned by :func:`evaluate`. Kept as plain strings so they flow
# straight into VerificationLog.Result and the templates.
AUTHENTIC = "Authentic"
SUSPICIOUS = "Suspicious"
EXPIRED = "Expired"
NOT_REGISTERED = "Not Registered"


def client_ip():
    """Best-effort client IP, honouring a single proxy hop if present."""
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or ""


def _is_public_ip(ip):
    try:
        return ip and ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def resolve_country(ip):
    """Resolve an IP to a country name, or ``None`` when it can't be determined.

    A custom resolver may be injected via ``app.config['COUNTRY_RESOLVER']``
    (a callable taking the IP and returning a country string or ``None``); this
    keeps the request path offline by default and makes the behaviour testable.
    Otherwise an external lookup is used only when ``GEO_LOOKUP`` is enabled and
    the address is a public IP. Any failure degrades gracefully to ``None``.
    """
    resolver = current_app.config.get("COUNTRY_RESOLVER")
    if resolver is not None:
        try:
            return resolver(ip)
        except Exception:
            return None

    if not current_app.config.get("GEO_LOOKUP") or not _is_public_ip(ip):
        return None
    try:
        url = current_app.config["GEO_LOOKUP_URL"].format(ip=ip)
        timeout = current_app.config["GEO_LOOKUP_TIMEOUT"]
        with urlopen(url, timeout=timeout) as response:
            country = json.load(response).get("country")
        return country or None
    except Exception:
        # Network/parse errors must never break verification.
        return None


def evaluate(unit, ip):
    """Decide the verification result for a found, in-date ``unit``.

    Returns ``(result, country, detail)`` and updates the unit's scan counter and
    flag state. The caller is responsible for committing the session.
    """
    country = resolve_country(ip)
    unit.VerificationCount = (unit.VerificationCount or 0) + 1

    # First verification of a unit: trust it once and remember where/when so a
    # later scan can be compared against this baseline.
    if unit.VerificationCount == 1 and not unit.IsFlagged:
        unit.FirstVerifiedAt = utcnow()
        unit.FirstVerifiedCountry = country
        return AUTHENTIC, country, "First verification of this unit."

    # A genuine unit is only ever verified once. A second scan means this QR
    # code has been copied onto another pack: reject it and keep it flagged.
    reasons = ["This unit's QR code has already been used - a genuine unit can only be verified once."]
    if country and unit.FirstVerifiedCountry and country != unit.FirstVerifiedCountry:
        reasons.append(f"Re-scanned from {country} but first verified in {unit.FirstVerifiedCountry}.")
    unit.IsFlagged = True
    unit.FlagReason = " ".join(reasons)
    return SUSPICIOUS, country, unit.FlagReason
