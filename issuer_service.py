"""Logika penerbitan lisensi; dapat dipakai GUI maupun pengujian tanpa UI."""
import base64
import json
import re
import shutil
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from tools.license_format import APP_ID, canonical_payload


def safe_name(value):
    return re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-") or "pelanggan"


def load_private_key(path, password):
    key = serialization.load_pem_private_key(
        Path(path).read_bytes(), password=password.encode("utf-8") if password else None,
    )
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Private key harus berupa Ed25519.")
    return key


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("File harus berupa JSON valid yang dapat dibaca.") from exc
    if not isinstance(data, dict):
        raise ValueError("Isi file JSON harus berupa object.")
    return data


def validate_activation(data, public_key):
    required = {
        "app_id", "license_id", "customer_name", "device_id", "issued_at",
        "edition", "signature",
    }
    if not required.issubset(data):
        raise ValueError("Format file aktivasi tidak lengkap.")
    if data["app_id"] != APP_ID:
        raise ValueError("File bukan lisensi Accounting Soft.")
    if data.get("action"):
        raise ValueError("File recovery tidak dapat digunakan sebagai file aktivasi asal.")
    try:
        public_key.verify(
            base64.b64decode(data["signature"], validate=True), canonical_payload(data),
        )
    except (InvalidSignature, ValueError, TypeError) as exc:
        raise ValueError("Signature file aktivasi tidak valid.") from exc
    return data


def sign_data(data, private_key):
    data["signature"] = base64.b64encode(private_key.sign(canonical_payload(data))).decode("ascii")
    return data


def issue_activation(private_key, customer_name, device_id, edition="Standard", support_until=None):
    if not customer_name.strip() or not device_id.strip():
        raise ValueError("Nama pelanggan dan Device ID wajib diisi.")
    if support_until:
        date.fromisoformat(support_until)
    data = {
        "app_id": APP_ID,
        "license_id": f"ACS-{uuid.uuid4().hex[:10].upper()}",
        "customer_name": customer_name.strip(),
        "device_id": device_id.strip().upper(),
        "issued_at": date.today().isoformat(),
        "support_until": support_until or None,
        "edition": edition.strip() or "Standard",
    }
    return sign_data(data, private_key)


def archive_activation(data, archive_root):
    license_dir = Path(archive_root) / "issued" / data["license_id"]
    activation_path = license_dir / "activation.json"
    license_dir.mkdir(parents=True, exist_ok=True)
    if activation_path.exists():
        archived = read_json(activation_path)
        if canonical_payload(archived) != canonical_payload(data) or archived.get("signature") != data.get("signature"):
            raise ValueError("License ID sudah ada, tetapi isi file berbeda. Proses dihentikan.")
    else:
        write_json(activation_path, data)
    return activation_path


def issue_recovery(private_key, activation_data, valid_hours=24):
    if not 1 <= int(valid_hours) <= 168:
        raise ValueError("Masa berlaku recovery harus antara 1–168 jam.")
    reset_id = f"RST-{uuid.uuid4().hex[:12].upper()}"
    data = {
        "app_id": APP_ID,
        "license_id": f"ACS-{uuid.uuid4().hex[:10].upper()}",
        "target_license_id": activation_data["license_id"],
        "customer_name": activation_data["customer_name"],
        "device_id": activation_data["device_id"],
        "issued_at": date.today().isoformat(),
        "support_until": activation_data.get("support_until"),
        "edition": activation_data["edition"],
        "action": "reset_admin_password",
        "reset_id": reset_id,
        "expires_at": (
            datetime.now(timezone.utc) + timedelta(hours=int(valid_hours))
        ).isoformat().replace("+00:00", "Z"),
    }
    return sign_data(data, private_key)


def archive_recovery(data, archive_root):
    recovery_dir = Path(archive_root) / "issued" / data["target_license_id"] / "recoveries"
    recovery_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = recovery_dir / f"{timestamp}_{data['reset_id']}.json"
    write_json(path, data, exclusive=True)
    return path


def write_json(path, data, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "x" if exclusive else "w"
    with path.open(mode, encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    return path


def copy_output(source, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError("File output sudah ada; pilih nama lain agar tidak tertimpa.")
    shutil.copy2(source, destination)
    return destination


def list_licenses(archive_root):
    issued = Path(archive_root) / "issued"
    rows = []
    if not issued.exists():
        return rows
    for activation_path in issued.glob("*/activation.json"):
        try:
            data = read_json(activation_path)
            recoveries = list((activation_path.parent / "recoveries").glob("*.json"))
            rows.append({**data, "recovery_count": len(recoveries), "path": str(activation_path)})
        except ValueError:
            continue
    return sorted(rows, key=lambda row: row.get("issued_at", ""), reverse=True)
