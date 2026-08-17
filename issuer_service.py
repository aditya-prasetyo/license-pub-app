"""Logika penerbitan lisensi; dapat dipakai GUI maupun pengujian tanpa UI."""
import base64
import io
import json
import re
import shutil
import sqlite3
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from werkzeug.utils import secure_filename

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from tools.license_format import APP_ID, canonical_payload
from terms_document import TERMS_VERSION, terms_hash

LICENSE_EDITIONS = frozenset({"Trial", "Basic", "Standard"})
TRIAL_DAYS = 30


def safe_name(value):
    return re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-") or "pelanggan"


def _next_year(value):
    try:
        return value.replace(year=value.year + 1)
    except ValueError:
        return value.replace(year=value.year + 1, day=28)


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
    if data.get("edition") not in LICENSE_EDITIONS:
        raise ValueError("Edisi lisensi harus Trial, Basic, atau Standard.")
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


def issue_activation(private_key, customer_name, device_id, edition="Standard", support_until=None, invoice_number=None,
                     *, license_id=None, valid_from=None, expires_at=None,
                     activation_sequence=1, previous_device_id=None, terms_version=TERMS_VERSION,
                     terms_digest=None):
    if not customer_name.strip() or not device_id.strip():
        raise ValueError("Nama pelanggan dan Device ID wajib diisi.")
    edition = edition.strip()
    if edition not in LICENSE_EDITIONS:
        raise ValueError("Edisi lisensi harus Trial, Basic, atau Standard.")
    if support_until:
        date.fromisoformat(support_until)
    start = date.fromisoformat(valid_from) if valid_from else date.today()
    is_trial = edition == "Trial"
    end = start + timedelta(days=TRIAL_DAYS) if is_trial else (date.fromisoformat(expires_at) if expires_at else _next_year(start))
    if end <= start:
        raise ValueError("Tanggal berakhir harus setelah tanggal mulai.")
    data = {
        "app_id": APP_ID,
        "format_version": 2,
        "license_id": license_id or f"ACS-{uuid.uuid4().hex[:10].upper()}",
        "customer_name": customer_name.strip(),
        "invoice_number": (invoice_number or "").strip() or None,
        "device_id": device_id.strip().upper(),
        "issued_at": date.today().isoformat(),
        "license_type": "trial" if is_trial else "perpetual",
        "valid_from": start.isoformat(),
        "expires_at": end.isoformat(),
        "grace_until": (end + timedelta(days=30)).isoformat(),
        "activation_sequence": int(activation_sequence),
        "previous_device_id": previous_device_id.upper() if previous_device_id else None,
        "support_until": support_until or None,
        "edition": edition,
        "terms_version": str(terms_version),
        "terms_hash": terms_digest or terms_hash(),
        "terms_package_required": True,
    }
    return sign_data(data, private_key)


def build_license_package(data, terms_archive):
    """Paket aktivasi/renewal yang mengikat JSON signed dengan dokumen Terms persis."""
    text_path = Path(terms_archive["text"])
    raw_terms = text_path.read_bytes()
    if __import__("hashlib").sha256(raw_terms).hexdigest() != data.get("terms_hash"):
        raise ValueError("Hash Terms arsip tidak cocok dengan data lisensi; penerbitan dihentikan.")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("license.json", json.dumps(data, indent=2, ensure_ascii=False))
        archive.writestr(text_path.name, raw_terms)
        pdf_path = Path(terms_archive["pdf"])
        if pdf_path.is_file():
            archive.write(pdf_path, pdf_path.name)
        archive.writestr("manifest.json", json.dumps({
            "format": "accounting-soft-license-package", "version": 1,
            "license_id": data["license_id"], "terms_version": data["terms_version"],
            "terms_hash": data["terms_hash"], "files": archive.namelist(),
        }, indent=2))
    output.seek(0)
    return output


def archive_activation(data, archive_root):
    license_dir = Path(archive_root) / "issued" / data["license_id"]
    activation_dir = license_dir / "activations"
    activation_dir.mkdir(parents=True, exist_ok=True)
    activation_path = activation_dir / f"{int(data.get('activation_sequence', 1)):04d}-{safe_name(data['device_id'])}.json"
    license_dir.mkdir(parents=True, exist_ok=True)
    if activation_path.exists():
        archived = read_json(activation_path)
        if canonical_payload(archived) != canonical_payload(data) or archived.get("signature") != data.get("signature"):
            raise ValueError("License ID sudah ada, tetapi isi file berbeda. Proses dihentikan.")
    else:
        write_json(activation_path, data)
    write_json(license_dir / "activation.json", data)
    return activation_path


ALLOWED_ATTACHMENT_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_ATTACHMENTS_PER_EVENT = 10


def archive_attachments(files, archive_root, license_id, event_type, sequence):
    """Arsipkan bukti pendukung secara lokal dan terpisah dari file lisensi."""
    uploaded = [item for item in files if item and item.filename]
    if not uploaded:
        return []
    if len(uploaded) > MAX_ATTACHMENTS_PER_EVENT:
        raise ValueError(f"Maksimal {MAX_ATTACHMENTS_PER_EVENT} lampiran untuk satu penerbitan.")
    if safe_name(license_id) != license_id:
        raise ValueError("License ID tidak aman untuk arsip lampiran.")
    folder = (
        Path(archive_root) / "issued" / license_id / "attachments"
        / f"{safe_name(event_type)}-{int(sequence):04d}-{uuid.uuid4().hex[:8]}"
    )
    folder.mkdir(parents=True, exist_ok=False)
    paths = []
    for number, uploaded_file in enumerate(uploaded, start=1):
        original = secure_filename(uploaded_file.filename)
        extension = Path(original).suffix.lower()
        if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
            raise ValueError("Lampiran hanya boleh PDF, JPG, JPEG, atau PNG.")
        filename = f"{number:02d}-{safe_name(Path(original).stem)}{extension}"
        path = folder / filename
        uploaded_file.save(path)
        paths.append(path)
    write_json(folder / "manifest.json", {
        "license_id": license_id, "event_type": event_type, "activation_sequence": int(sequence),
        "archived_at": datetime.now(timezone.utc).isoformat(),
        "files": [path.name for path in paths],
    })
    return paths


def registry_path(archive_root):
    return Path(archive_root) / "data" / "issuer.db"


def _registry(archive_root):
    path = registry_path(archive_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
          license_id TEXT PRIMARY KEY, customer_name TEXT NOT NULL,
          contact_name TEXT, email TEXT, phone TEXT, edition TEXT NOT NULL,
          purchase_date TEXT NOT NULL, anniversary TEXT NOT NULL,
          active_device_id TEXT NOT NULL, activation_sequence INTEGER NOT NULL DEFAULT 1,
          status TEXT NOT NULL DEFAULT 'active', notes TEXT, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS issuance_log (
          id INTEGER PRIMARY KEY AUTOINCREMENT, license_id TEXT NOT NULL,
          event_type TEXT NOT NULL, device_id TEXT NOT NULL, sequence INTEGER NOT NULL,
          issued_at TEXT NOT NULL, expires_at TEXT, output_path TEXT
        );
    """)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(customers)")}
    if "void_reason" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN void_reason TEXT")
    if "voided_at" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN voided_at TEXT")
    if "invoice_number" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN invoice_number TEXT")
    return conn


def register_activation(archive_root, data, *, contact_name=None, email=None, phone=None, invoice_number=None, notes=None, event_type="new"):
    now = datetime.now(timezone.utc).isoformat()
    with _registry(archive_root) as conn:
        existing = conn.execute("SELECT * FROM customers WHERE license_id=?", (data["license_id"],)).fetchone()
        if event_type == "new" and not existing and not ((email or "").strip() or (phone or "").strip()):
            raise ValueError("Email atau nomor WhatsApp/telepon pelanggan wajib diisi untuk verifikasi.")
        if existing and int(data.get("activation_sequence", 1)) <= existing["activation_sequence"]:
            raise ValueError("Nomor urut aktivasi harus lebih besar dari aktivasi terakhir.")
        contact_name = contact_name if contact_name is not None else (existing["contact_name"] if existing else "")
        email = email if email is not None else (existing["email"] if existing else "")
        phone = phone if phone is not None else (existing["phone"] if existing else "")
        invoice_number = invoice_number if invoice_number is not None else (existing["invoice_number"] if existing else "")
        notes = notes if notes is not None else (existing["notes"] if existing else "")
        purchase_date = existing["purchase_date"] if existing else data["issued_at"]
        conn.execute("""INSERT INTO customers
          (license_id,customer_name,contact_name,email,phone,invoice_number,edition,purchase_date,anniversary,
           active_device_id,activation_sequence,status,notes,updated_at)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(license_id) DO UPDATE SET customer_name=excluded.customer_name,
          contact_name=excluded.contact_name,email=excluded.email,phone=excluded.phone,invoice_number=excluded.invoice_number,
          edition=excluded.edition,active_device_id=excluded.active_device_id,
          activation_sequence=excluded.activation_sequence,status='active',notes=excluded.notes,
          updated_at=excluded.updated_at""", (
            data["license_id"], data["customer_name"], contact_name, email, phone, invoice_number, data["edition"],
            purchase_date, data["expires_at"], data["device_id"], data["activation_sequence"],
            "active", notes, now,
        ))
        detail = data.get("correction_reason") if event_type == "correction" else None
        conn.execute("INSERT INTO issuance_log (license_id,event_type,device_id,sequence,issued_at,expires_at,output_path) VALUES (?,?,?,?,?,?,?)",
                     (data["license_id"], event_type, data["device_id"], data["activation_sequence"], now, data["expires_at"], detail))


def get_customer(archive_root, license_id):
    with _registry(archive_root) as conn:
        row = conn.execute("SELECT * FROM customers WHERE license_id=?", (license_id,)).fetchone()
        return dict(row) if row else None


def get_active_customer_by_device(archive_root, device_id, *, exclude_license_id=None):
    """Lisensi aktif pada Device ID; dipakai sebelum penerbitan baru."""
    query = "SELECT * FROM customers WHERE active_device_id=? AND status='active'"
    values = [device_id.strip().upper()]
    if exclude_license_id:
        query += " AND license_id<>?"
        values.append(exclude_license_id)
    with _registry(archive_root) as conn:
        row = conn.execute(query, values).fetchone()
        return dict(row) if row else None


def list_license_history(archive_root, license_id):
    with _registry(archive_root) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM issuance_log WHERE license_id=? ORDER BY sequence DESC, id DESC", (license_id,),
        )]


def list_license_attachments(archive_root, license_id):
    root = Path(archive_root) / "issued" / safe_name(license_id) / "attachments"
    if not root.exists():
        return []
    return sorted(path for path in root.glob("*/*") if path.is_file() and path.name != "manifest.json")


def void_license(archive_root, license_id, reason):
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("Alasan pembatalan lisensi wajib diisi.")
    now = datetime.now(timezone.utc).isoformat()
    with _registry(archive_root) as conn:
        customer = conn.execute("SELECT * FROM customers WHERE license_id=?", (license_id,)).fetchone()
        if not customer:
            raise ValueError("License ID tidak ditemukan di registry penerbit.")
        if customer["status"] == "void":
            raise ValueError("Lisensi ini sudah berstatus Void.")
        conn.execute("UPDATE customers SET status='void', void_reason=?, voided_at=?, updated_at=? WHERE license_id=?",
                     (reason, now, now, license_id))
        conn.execute("INSERT INTO issuance_log (license_id,event_type,device_id,sequence,issued_at,expires_at,output_path) VALUES (?,?,?,?,?,?,?)",
                     (license_id, "void", customer["active_device_id"], customer["activation_sequence"], now, customer["anniversary"], reason))


def delete_license(archive_root, license_id, confirmation):
    """Hapus registry dan arsip penerbit setelah konfirmasi License ID secara eksplisit."""
    if confirmation != license_id:
        raise ValueError("Konfirmasi tidak cocok. Ketik License ID persis seperti yang ditampilkan.")
    if safe_name(license_id) != license_id:
        raise ValueError("License ID tidak aman untuk dihapus.")
    with _registry(archive_root) as conn:
        customer = conn.execute("SELECT * FROM customers WHERE license_id=?", (license_id,)).fetchone()
        if not customer:
            raise ValueError("License ID tidak ditemukan di registry penerbit.")
    issued_root = (Path(archive_root) / "issued").resolve()
    license_dir = (issued_root / license_id).resolve()
    try:
        license_dir.relative_to(issued_root)
    except ValueError as exc:
        raise ValueError("Lokasi arsip lisensi tidak aman.") from exc
    if license_dir.exists():
        shutil.rmtree(license_dir)
    now = datetime.now(timezone.utc).isoformat()
    with _registry(archive_root) as conn:
        conn.execute("DELETE FROM issuance_log WHERE license_id=?", (license_id,))
        conn.execute("DELETE FROM customers WHERE license_id=?", (license_id,))
    deletion_log = Path(archive_root) / "data" / "deletion-log.jsonl"
    deletion_log.parent.mkdir(parents=True, exist_ok=True)
    with deletion_log.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"license_id": license_id, "deleted_at": now}) + "\n")


def issue_correction(private_key, archive_root, license_id, *, customer_name=None, device_id=None,
                     expires_at=None, support_until=None, invoice_number=None, reason, edition=None,
                     terms_version=TERMS_VERSION, terms_digest=None):
    """Terbitkan paket pengganti untuk membetulkan data periode lisensi.

    Status superseded bersifat catatan penerbit; file offline lama tidak bisa dicabut.
    """
    customer = get_customer(archive_root, license_id)
    if not customer or customer["status"] != "active":
        raise ValueError("Hanya lisensi aktif yang dapat dikoreksi.")
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("Alasan koreksi wajib diisi.")
    target_edition = (edition or customer["edition"]).strip()
    if target_edition not in LICENSE_EDITIONS:
        raise ValueError("Edisi koreksi harus Trial, Basic, atau Standard.")
    if customer["edition"] != "Trial" and target_edition == "Trial":
        raise ValueError("Lisensi berbayar tidak dapat diubah menjadi Trial melalui koreksi.")
    current_path = Path(archive_root) / "issued" / license_id / "activation.json"
    current_data = read_json(current_path) if current_path.is_file() else {}
    start = date.fromisoformat(current_data.get("valid_from", customer["purchase_date"]))
    end = date.fromisoformat(expires_at) if expires_at else date.fromisoformat(customer["anniversary"])
    if end <= start:
        raise ValueError("Tanggal akhir koreksi harus setelah tanggal mulai aktivasi.")
    target_name = (customer_name or customer["customer_name"]).strip()
    target_device = (device_id or customer["active_device_id"]).strip().upper()
    conflict = get_active_customer_by_device(archive_root, target_device, exclude_license_id=license_id)
    if conflict:
        raise ValueError(f"Device ID sudah dipakai lisensi aktif lain ({conflict['license_id']}).")
    data = issue_activation(
        private_key, target_name, target_device, target_edition,
        license_id=license_id, valid_from=start.isoformat(), expires_at=end.isoformat(),
        activation_sequence=customer["activation_sequence"] + 1,
        previous_device_id=customer["active_device_id"] if target_device != customer["active_device_id"] else None,
        support_until=support_until or current_data.get("support_until"),
        invoice_number=invoice_number or current_data.get("invoice_number"),
        terms_version=terms_version, terms_digest=terms_digest,
    )
    data["correction_reason"] = reason
    return sign_data({key: value for key, value in data.items() if key != "signature"}, private_key)


def list_customers(archive_root):
    with _registry(archive_root) as conn:
        rows = [dict(row) for row in conn.execute("SELECT * FROM customers ORDER BY anniversary, customer_name")]
    today = date.today()
    for row in rows:
        remaining = (date.fromisoformat(row["anniversary"]) - today).days
        row["days_remaining"] = remaining
        row["renewal_status"] = "void" if row["status"] == "void" else "expired" if remaining < 0 else "90_days" if remaining <= 90 else "active"
    return rows


def issue_renewal(private_key, archive_root, license_id, device_id=None, expires_at=None,
                  terms_version=TERMS_VERSION, terms_digest=None):
    customer = get_customer(archive_root, license_id)
    if not customer:
        legacy_path = Path(archive_root) / "issued" / license_id / "activation.json"
        if legacy_path.exists():
            legacy = read_json(legacy_path)
            if "expires_at" not in legacy:
                start = date.fromisoformat(legacy["issued_at"])
                legacy.update({"expires_at": _next_year(start).isoformat(), "activation_sequence": 1})
            register_activation(archive_root, legacy, event_type="legacy_import")
            customer = get_customer(archive_root, license_id)
        if not customer:
            raise ValueError("License ID tidak ditemukan di registry penerbit.")
    old_device = customer["active_device_id"]
    if customer["edition"] == "Trial":
        raise ValueError("Lisensi Trial tidak dapat diperpanjang. Terbitkan Basic atau Standard setelah pembelian.")
    target_device = (device_id or old_device).strip().upper()
    old_end = date.fromisoformat(customer["anniversary"])
    start = max(date.today(), old_end)
    end = date.fromisoformat(expires_at) if expires_at else _next_year(old_end)
    return issue_activation(
        private_key, customer["customer_name"], target_device, customer["edition"],
        license_id=license_id, valid_from=start.isoformat(), expires_at=end.isoformat(),
        activation_sequence=customer["activation_sequence"] + 1,
        previous_device_id=old_device if target_device != old_device else None,
        terms_version=terms_version, terms_digest=terms_digest,
    )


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


def authorize_recovery(archive_root, activation_data):
    customer = get_customer(archive_root, activation_data["license_id"])
    if not customer:
        raise ValueError("Pelanggan belum tercatat di registry penerbit.")
    if not (customer.get("email") or customer.get("phone")):
        raise ValueError("Kontak pelanggan belum lengkap; verifikasi dan lengkapi sebelum recovery.")
    if activation_data["device_id"] != customer["active_device_id"]:
        raise ValueError("File berasal dari perangkat lama, bukan perangkat aktif terakhir.")
    if int(activation_data.get("activation_sequence", 1)) != customer["activation_sequence"]:
        raise ValueError("File aktivasi bukan periode terakhir yang tercatat.")
    return customer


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
    registry_rows = list_customers(archive_root)
    if registry_rows:
        for row in registry_rows:
            recovery_dir = issued / row["license_id"] / "recoveries"
            row["recovery_count"] = len(list(recovery_dir.glob("*.json")))
            row["device_id"] = row["active_device_id"]
            row["issued_at"] = row["purchase_date"]
            rows.append(row)
        return rows
    for activation_path in issued.glob("*/activation.json"):
        try:
            data = read_json(activation_path)
            recoveries = list((activation_path.parent / "recoveries").glob("*.json"))
            rows.append({**data, "recovery_count": len(recoveries), "path": str(activation_path)})
        except ValueError:
            continue
    return sorted(rows, key=lambda row: row.get("issued_at", ""), reverse=True)
