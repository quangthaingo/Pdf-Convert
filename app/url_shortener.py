"""Persistent URL shortener backed by Google Cloud Firestore REST API (with local JSON fallback)."""

import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

import google.auth
from google.auth.transport.requests import AuthorizedSession

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "neural-parity-4tpdm").strip()
FIRESTORE_DATABASE_ID = os.getenv("FIRESTORE_DATABASE_ID", "pdf-convert-db").strip()
COLLECTION = "short_links"

_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
_CODE_RE = re.compile(r"^[a-zA-Z0-9_-]{3,32}$")
_RESERVED_CODES = {"api", "static", "favicon", "health", "admin", "login", "docs", "openapi"}

_LOCAL_LOCK = threading.Lock()
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOCAL_STORE_PATH = os.path.join(_PROJECT_ROOT, "output", "short_links.json")

_SESSION_LOCK = threading.Lock()
_FIRESTORE_SESSION: Optional[AuthorizedSession] = None
_FIRESTORE_DISABLED = False


def _get_firestore_session() -> Optional[AuthorizedSession]:
    """Return an authorized session for Firestore REST API, or None if ADC is unavailable."""
    global _FIRESTORE_SESSION, _FIRESTORE_DISABLED
    if _FIRESTORE_DISABLED or not GCP_PROJECT_ID or not FIRESTORE_DATABASE_ID:
        return None
    if _FIRESTORE_SESSION is not None:
        return _FIRESTORE_SESSION
    with _SESSION_LOCK:
        if _FIRESTORE_SESSION is not None:
            return _FIRESTORE_SESSION
        try:
            creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/datastore"])
            _FIRESTORE_SESSION = AuthorizedSession(creds)
            return _FIRESTORE_SESSION
        except Exception:
            _FIRESTORE_DISABLED = True
            return None


def _doc_base_url() -> str:
    return (
        f"https://firestore.googleapis.com/v1/projects/{GCP_PROJECT_ID}"
        f"/databases/{FIRESTORE_DATABASE_ID}/documents"
    )


def _doc_name(code: str) -> str:
    return f"projects/{GCP_PROJECT_ID}/databases/{FIRESTORE_DATABASE_ID}/documents/{COLLECTION}/{code}"


def _to_fs_fields(record: dict) -> dict:
    return {
        "fields": {
            "code": {"stringValue": record["code"]},
            "url": {"stringValue": record["url"]},
            "title": {"stringValue": record.get("title", "")},
            "clicks": {"integerValue": str(int(record.get("clicks", 0)))},
            "created_at": {"stringValue": record["created_at"]},
            "created_ts": {"integerValue": str(int(record.get("created_ts", 0)))},
        }
    }


def _from_fs_doc(doc: dict) -> dict:
    fields = doc.get("fields") or {}
    return {
        "code": fields.get("code", {}).get("stringValue", ""),
        "url": fields.get("url", {}).get("stringValue", ""),
        "title": fields.get("title", {}).get("stringValue", ""),
        "clicks": int(fields.get("clicks", {}).get("integerValue", 0) or 0),
        "created_at": fields.get("created_at", {}).get("stringValue", ""),
        "created_ts": int(fields.get("created_ts", {}).get("integerValue", 0) or 0),
    }


def _read_local_store() -> dict[str, dict]:
    if not os.path.exists(_LOCAL_STORE_PATH):
        return {}
    try:
        with open(_LOCAL_STORE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_local_store(data: dict[str, dict]) -> None:
    os.makedirs(os.path.dirname(_LOCAL_STORE_PATH), exist_ok=True)
    with open(_LOCAL_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def validate_url(raw_url: str) -> str:
    url = (raw_url or "").strip()
    if not url:
        raise ValueError("Vui lòng nhập đường link cần rút gọn.")
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or "." not in parsed.netloc:
        raise ValueError("Đường link không hợp lệ. Ví dụ: https://vnpt.com.vn/...")
    if len(url) > 4096:
        raise ValueError("Đường link quá dài (tối đa 4096 ký tự).")
    return url


def _generate_random_code(length: int = 6) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def get_short_link(code: str) -> Optional[dict]:
    code = (code or "").strip()
    if not code or not _CODE_RE.match(code):
        return None

    session = _get_firestore_session()
    if session is not None:
        resp = session.get(f"{_doc_base_url()}/{COLLECTION}/{code}", timeout=8)
        if resp.status_code == 200:
            return _from_fs_doc(resp.json())
        if resp.status_code == 404:
            return None
        # Unexpected Firestore error -> fall through to local store check

    with _LOCAL_LOCK:
        return _read_local_store().get(code)


def create_short_link(raw_url: str, custom_code: str = "", title: str = "") -> dict:
    url = validate_url(raw_url)
    alias = (custom_code or "").strip()
    clean_title = (title or "").strip()[:120]

    if alias:
        if not _CODE_RE.match(alias):
            raise ValueError("Đuôi rút gọn chỉ gồm 3–32 ký tự chữ, số, dấu gạch ngang (-) hoặc gạch dưới (_).")
        if alias.lower() in _RESERVED_CODES:
            raise ValueError(f"Đuôi '{alias}' là từ khóa hệ thống, vui lòng chọn tên khác.")

    now_ts = int(time.time())
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    session = _get_firestore_session()
    if session is not None:
        candidates = [alias] if alias else [_generate_random_code(6) for _ in range(5)]
        for code in candidates:
            record = {
                "code": code,
                "url": url,
                "title": clean_title,
                "clicks": 0,
                "created_at": now_iso,
                "created_ts": now_ts,
            }
            resp = session.post(
                f"{_doc_base_url()}/{COLLECTION}",
                params={"documentId": code},
                json=_to_fs_fields(record),
                timeout=10,
            )
            if resp.status_code == 200:
                return _from_fs_doc(resp.json())
            if resp.status_code == 409:
                if alias:
                    raise FileExistsError(f"Đuôi rút gọn '{alias}' đã tồn tại, vui lòng chọn tên khác.")
                continue
            raise RuntimeError(f"Lỗi lưu Firestore ({resp.status_code}): {resp.text[:200]}")
        raise RuntimeError("Không thể sinh mã rút gọn duy nhất, vui lòng thử lại.")

    # Local JSON fallback (for local development without GCP ADC)
    with _LOCAL_LOCK:
        store = _read_local_store()
        if alias:
            if alias in store:
                raise FileExistsError(f"Đuôi rút gọn '{alias}' đã tồn tại, vui lòng chọn tên khác.")
            code = alias
        else:
            code = _generate_random_code(6)
            while code in store:
                code = _generate_random_code(6)

        record = {
            "code": code,
            "url": url,
            "title": clean_title,
            "clicks": 0,
            "created_at": now_iso,
            "created_ts": now_ts,
        }
        store[code] = record
        _write_local_store(store)
        return record


def increment_clicks(code: str) -> None:
    """Atomically increment click counter for a short link."""
    session = _get_firestore_session()
    if session is not None:
        try:
            payload = {
                "writes": [
                    {
                        "transform": {
                            "document": _doc_name(code),
                            "fieldTransforms": [
                                {"fieldPath": "clicks", "increment": {"integerValue": "1"}}
                            ],
                        }
                    }
                ]
            }
            session.post(f"{_doc_base_url()}:commit", json=payload, timeout=5)
            return
        except Exception:
            pass

    with _LOCAL_LOCK:
        store = _read_local_store()
        if code in store:
            store[code]["clicks"] = int(store[code].get("clicks", 0)) + 1
            _write_local_store(store)


def list_short_links(limit: int = 25) -> list[dict]:
    session = _get_firestore_session()
    if session is not None:
        try:
            resp = session.get(
                f"{_doc_base_url()}/{COLLECTION}",
                params={"pageSize": min(max(limit, 1), 100)},
                timeout=8,
            )
            if resp.status_code == 200:
                docs = resp.json().get("documents") or []
                items = [_from_fs_doc(d) for d in docs]
                items.sort(key=lambda x: x.get("created_ts", 0), reverse=True)
                return items[:limit]
        except Exception:
            pass

    with _LOCAL_LOCK:
        items = list(_read_local_store().values())
        items.sort(key=lambda x: x.get("created_ts", 0), reverse=True)
        return items[:limit]


def delete_short_link(code: str) -> bool:
    code = (code or "").strip()
    if not code or not _CODE_RE.match(code):
        return False

    session = _get_firestore_session()
    if session is not None:
        resp = session.delete(f"{_doc_base_url()}/{COLLECTION}/{code}", timeout=8)
        if resp.status_code in (200, 204):
            return True
        if resp.status_code == 404:
            return False

    with _LOCAL_LOCK:
        store = _read_local_store()
        if code in store:
            del store[code]
            _write_local_store(store)
            return True
        return False
