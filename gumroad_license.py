from __future__ import annotations

import datetime
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request

GUMROAD_PRODUCT_ID = "1vKqx0vWmSRiDUZwlkUcfA=="  # <-- Paste your Gumroad Product ID here
VERIFY_URL = "https://gumroad.com"
LICENSE_TERM_DAYS = 365

# Store SHA-256 hex digests of complimentary partner keys.
# Generate a hash with:
#   python -c "import hashlib; print(hashlib.sha256(b'YOUR-KEY-HERE').hexdigest())"
COMPLIMENTARY_KEY_HASHES: dict[str, str] = {
    "86f3e34e66df7715a6fd17a84810ea63ce71352e5b1b356badeda47d917e088d": "Non-Commercial License",
    "3f296499723d695d4ffbb69942a90914ca450af7602ab2cd93bae0d34497b732": "Test License",
    "8f4e0643c47c58a6c74aecb16051b86bb7559dc19e9cbbbdaa8774a13daafab7": "Creator's License"
}


def get_license_file_path(app_name: str = "LighthackBridge") -> str:
    appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
    cfg_dir = os.path.join(appdata, app_name)
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "license.json")


def load_saved_license() -> dict:
    path = get_license_file_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"mode": "unverified"}


def save_license_state(state: dict) -> None:
    path = get_license_file_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def hash_license_key(key: str) -> str:
    return hashlib.sha256(key.strip().encode("utf-8")).hexdigest()


def check_cached_license() -> tuple[bool, str]:
    """
    Checks local cached license so the app works offline in a theatre booth.
    Returns (is_authorized, status_message).
    """
    state = load_saved_license()
    mode = state.get("mode", "unverified")

    if mode == "educational":
        return True, "Educational / Non-Commercial License (Free)"

    if mode == "complimentary":
        venue = state.get("licensee", "Partner Venue")
        return True, f"Complimentary Commercial License ({venue})"

    if mode == "commercial":
        expires_str = state.get("expires_at", "")
        licensee = state.get("licensee", "Commercial Licensee")
        try:
            expires_dt = datetime.datetime.fromisoformat(expires_str)
            now = datetime.datetime.now(datetime.timezone.utc)
            if now <= expires_dt:
                days_left = (expires_dt - now).days
                return True, f"Commercial License: {licensee} ({days_left} days remaining)"
            else:
                return False, "Commercial license expired (12-month term ended). Please renew."
        except Exception:
            return False, "Saved license data invalid. Please re-verify key."

    return False, "No active license configured."


def verify_gumroad_key(license_key: str) -> tuple[bool, str]:
    """
    Verifies a license key against hashed complimentary keys or Gumroad's API,
    and caches the activation locally for offline show use.
    """
    key = license_key.strip()
    if not key:
        return False, "Please enter a license key."

    # 1. Check SHA-256 hashed complimentary venue keys (works 100% offline)
    key_digest = hash_license_key(key)
    if key_digest in COMPLIMENTARY_KEY_HASHES:
        venue_name = COMPLIMENTARY_KEY_HASHES[key_digest]
        save_license_state({
            "mode": "complimentary",
            "key_hash": key_digest,
            "licensee": venue_name,
            "verified_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        return True, f"Activated Complimentary Commercial License for {venue_name}."

    # 2. Otherwise verify online against Gumroad's license API
    payload = urllib.parse.urlencode({
        "product_id": GUMROAD_PRODUCT_ID,
        "license_key": key,
        "increment_uses_count": "true",
    }).encode("utf-8")

    req = urllib.request.Request(VERIFY_URL, data=payload, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            err_data = json.loads(e.read().decode("utf-8"))
            return False, err_data.get("message", "Invalid license key.")
        except Exception:
            return False, f"License verification failed (HTTP {e.code})."
    except urllib.error.URLError:
        return False, "No internet connection. Connect online once to activate your license key."
    except Exception as e:
        return False, f"Verification error: {e}"

    if not data.get("success"):
        return False, data.get("message", "License key could not be verified.")

    purchase = data.get("purchase", {})
    if purchase.get("refunded") or purchase.get("chargebacked") or purchase.get("disputed"):
        return False, "This license has been refunded or disputed and is no longer valid."

    created_str = purchase.get("created_at", "")
    try:
        created_dt = datetime.datetime.fromisoformat(created_str.replace("Z", "+00:00"))
    except Exception:
        created_dt = datetime.datetime.now(datetime.timezone.utc)

    expires_dt = created_dt + datetime.timedelta(days=LICENSE_TERM_DAYS)
    now = datetime.datetime.now(datetime.timezone.utc)
    if now > expires_dt:
        return False, "This 12-month commercial license has expired. Please purchase a renewal."

    licensee = purchase.get("full_name") or purchase.get("email") or "Licensed Venue"
    save_license_state({
        "mode": "commercial",
        "key_hash": key_digest,
        "licensee": licensee,
        "purchase_id": purchase.get("id", ""),
        "created_at": created_dt.isoformat(),
        "expires_at": expires_dt.isoformat(),
        "verified_at": now.isoformat(),
    })
    days_left = (expires_dt - now).days
    return True, f"Commercial license active for {licensee} ({days_left} days remaining)."
