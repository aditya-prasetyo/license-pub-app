"""Format lisensi bersama untuk tool penerbit accounting-soft."""
import hashlib
import json

APP_ID = "accounting-soft"


def device_reference(device_id):
    """Referensi perangkat anonim untuk manifest/paket lisensi bertanda tangan."""
    normalized = str(device_id or "").strip().upper()
    return "sha256:" + hashlib.sha256(f"{APP_ID}|device|{normalized}".encode("utf-8")).hexdigest()


def canonical_payload(data):
    payload = {key: value for key, value in data.items() if key != "signature"}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
