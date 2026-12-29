import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
import aiohttp

from config import FIREBASE_PROJECT_ID, FIREBASE_API_KEY, LICENSE_SIGN_SECRET

KEY_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _fs_base() -> str:
    return f"https://firestore.googleapis.com/v1/projects/{FIREBASE_PROJECT_ID}/databases/(default)/documents/licenses"


def fmt_utc_datetime(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def generate_license_key() -> str:
    s = "".join(secrets.choice(KEY_CHARS) for _ in range(12))
    return f"FB-{s[:4]}-{s[4:8]}-{s[8:12]}"


def sign_license(key: str, bound_hwid: str, expires_at: str, created_at: str) -> str:
    bound_token = bound_hwid.strip().upper() if bound_hwid and bound_hwid.strip() else "AUTO"
    msg = f"{key}|{bound_token}|{expires_at}|{created_at}"
    return hmac.new(
        LICENSE_SIGN_SECRET.encode("utf-8"),
        msg.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _to_fs_fields(obj: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in obj.items():
        if isinstance(v, int) and not isinstance(v, bool):
            out[k] = {"integerValue": str(v)}
        else:
            out[k] = {"stringValue": "" if v is None else str(v)}
    return out


def _parse_fs_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    f = doc.get("fields", {})

    def _str(k: str, d: str = "") -> str:
        val = f.get(k, {})
        return str(val["stringValue"]) if "stringValue" in val else d

    def _num(k: str, d: int = 0) -> int:
        val = f.get(k, {})
        if "integerValue" in val:
            return int(val["integerValue"])
        if "doubleValue" in val:
            return int(float(val["doubleValue"]))
        return d

    doc_id = doc.get("name", "").split("/")[-1]
    return {
        "license_key": _str("license_key", doc_id),
        "client_name": _str("client_name", "Unknown"),
        "bound_hwid": _str("bound_hwid", ""),
        "status": _str("status", "active"),
        "created_at": _str("created_at", ""),
        "expires_at": _str("expires_at", "Lifetime"),
        "last_seen": _str("last_seen", "Never"),
        "last_ip": _str("last_ip", "—"),
        "total_resends": _num("total_resends", 0),
        "note": _str("note", ""),
        "auth_sig": _str("auth_sig", ""),
    }


async def create_firebase_license(
    client_name: str,
    duration_days: int = 30,
    bound_hwid: str = "",
    note: str = "",
) -> Dict[str, Any]:
    """
    Creates a 1-device license key in Firebase Firestore matching licence auth asik/index.html.
    If bound_hwid is empty, it auto-locks to the 1st device on first run.
    """
    now = datetime.now(timezone.utc)
    created_at = fmt_utc_datetime(now)
    if duration_days and duration_days > 0:
        expires_at = fmt_utc_datetime(now + timedelta(days=int(duration_days)))
    else:
        expires_at = "Lifetime"

    new_key = generate_license_key()
    clean_hwid = bound_hwid.strip().upper() if bound_hwid else ""
    auth_sig = sign_license(new_key, clean_hwid, expires_at, created_at)

    fields = _to_fs_fields(
        {
            "license_key": new_key,
            "client_name": client_name,
            "bound_hwid": clean_hwid,
            "status": "active",
            "created_at": created_at,
            "expires_at": expires_at,
            "last_seen": "Never",
            "last_login": "Never",
            "last_ip": "—",
            "total_resends": 0,
            "active_uptime": "—",
            "client_version": "v3.0 Ultra",
            "total_checks": 0,
            "note": note,
            "auth_sig": auth_sig,
        }
    )

    url = f"{_fs_base()}?documentId={new_key}&key={FIREBASE_API_KEY}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json={"fields": fields}, timeout=15) as resp:
                if resp.status in (200, 201):
                    return {
                        "ok": True,
                        "license_key": new_key,
                        "expires_at": expires_at,
                        "created_at": created_at,
                        "bound_hwid": clean_hwid or "Auto-Locks on 1st Device",
                    }
                err_txt = await resp.text()
                return {"ok": False, "error": f"Firebase HTTP {resp.status}: {err_txt[:200]}"}
        except Exception as e:
            return {"ok": False, "error": f"Firebase connection failed: {e}"}


async def get_firebase_license(license_key: str) -> Optional[Dict[str, Any]]:
    url = f"{_fs_base()}/{license_key.strip()}?key={FIREBASE_API_KEY}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, timeout=15) as resp:
                if resp.status == 200:
                    return _parse_fs_doc(await resp.json())
                return None
        except Exception:
            return None


async def patch_firebase_license(license_key: str, updates: Dict[str, Any]) -> bool:
    mask = "&".join(f"updateMask.fieldPaths={k}" for k in updates.keys())
    url = f"{_fs_base()}/{license_key.strip()}?{mask}&currentDocument.exists=true&key={FIREBASE_API_KEY}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.patch(
                url, json={"fields": _to_fs_fields(updates)}, timeout=15
            ) as resp:
                return resp.status == 200
        except Exception:
            return False


async def delete_firebase_license(license_key: str) -> bool:
    url = f"{_fs_base()}/{license_key.strip()}?key={FIREBASE_API_KEY}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.delete(url, timeout=15) as resp:
                return resp.status == 200
        except Exception:
            return False
