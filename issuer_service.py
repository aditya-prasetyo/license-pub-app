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

from tools.license_format import APP_ID, canonical_payload, device_reference
from terms_document import TERMS_VERSION, ensure_terms_archive, get_terms_archive, terms_hash

LICENSE_EDITIONS = frozenset({"Trial", "Basic", "Standard"})
TRIAL_DAYS = 30
ACTIVATION_VALIDATION_DAYS = 30
ACTIVATION_GRACE_DAYS = 30
MANIFEST_VALIDATION_POLICY = {
    "mode": "client-online-check-30d-v1",
    "valid_days": ACTIVATION_VALIDATION_DAYS,
    "grace_days": ACTIVATION_GRACE_DAYS,
}
DEFAULT_ISSUER_KEY_ID = "license-soft-default"
KEY_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")


def safe_name(value):
    return re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-") or "pelanggan"


def normalize_issuer_key_id(value):
    key_id = str(value or "").strip().lower()
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise ValueError("Key ID penerbit hanya boleh huruf kecil, angka, tanda hubung, atau underscore (3–64 karakter).")
    return key_id


def public_key_fingerprint(public_key):
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return "sha256:" + __import__("hashlib").sha256(raw).hexdigest()


def signing_keyring_path(archive_root):
    return Path(archive_root) / "data" / "signing-keyring.json"


def license_reference(license_id):
    """Referensi lisensi anonim untuk manifest publik GitHub."""
    normalized = str(license_id or "").strip().upper()
    return "sha256:" + __import__("hashlib").sha256(f"{APP_ID}|license|{normalized}".encode("utf-8")).hexdigest()


def register_signing_key(archive_root, key_id, private_key):
    """Catat public key penerbit lokal; private key tidak pernah diarsipkan."""
    key_id = normalize_issuer_key_id(key_id)
    public_key = private_key.public_key()
    pem = public_key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    path = signing_keyring_path(archive_root)
    try:
        keyring = read_json(path)
    except ValueError:
        keyring = {"format": "bayana-license-keyring", "version": 1, "keys": {}}
    if keyring.get("format") != "bayana-license-keyring" or not isinstance(keyring.get("keys"), dict):
        raise ValueError("Format keyring penerbit tidak valid.")
    previous = keyring["keys"].get(key_id)
    if previous and previous.get("public_key_pem") != pem:
        raise ValueError(
            f"Key ID {key_id} sudah terdaftar untuk public key lain. Gunakan key ID baru atau lakukan rotasi key resmi."
        )
    keyring["keys"][key_id] = {
        "public_key_pem": pem,
        "fingerprint": public_key_fingerprint(public_key),
        "registered_at": previous.get("registered_at") if previous else datetime.now(timezone.utc).isoformat(),
    }
    write_json(path, keyring)
    return keyring["keys"][key_id]


def _manifest_state_path(archive_root):
    return Path(archive_root) / "data" / "manifest-state.json"


def _manifest_state(archive_root):
    try:
        return read_json(_manifest_state_path(archive_root))
    except ValueError:
        return {}


def mark_manifest_published(archive_root, manifest, release_url):
    """Catat revision yang benar-benar sudah tersedia pada GitHub Release."""
    state = _manifest_state(archive_root)
    state.update({
        "published_revision": int(manifest["revision"]),
        "published_at": datetime.now(timezone.utc).isoformat(),
        "published_terms_version": str(manifest["terms"]["version"]),
        "release_url": release_url,
    })
    write_json(_manifest_state_path(archive_root), state)


def manifest_publication_status(archive_root):
    """Ringkas perubahan penerbit yang belum tercakup manifest publik."""
    state = _manifest_state(archive_root)
    published_at = str(state.get("published_at") or "")
    pending = 0
    for customer in list_customers(archive_root):
        if str(customer.get("updated_at") or "") > published_at:
            pending += 1

    deletion_log = Path(archive_root) / "data" / "deletion-log.jsonl"
    if deletion_log.is_file():
        try:
            for line in deletion_log.read_text(encoding="utf-8").splitlines():
                item = json.loads(line)
                if str(item.get("deleted_at") or "") > published_at:
                    pending += 1
        except (OSError, json.JSONDecodeError):
            # Log tidak menghalangi operasi penerbit; tetap tampilkan status
            # konservatif agar penerbit dapat memilih publikasi ulang.
            pending = max(1, pending)

    current_terms = get_terms_archive(archive_root, TERMS_VERSION)["version"]
    terms_changed = str(state.get("published_terms_version") or "") != str(current_terms)
    return {
        "pending_count": pending + (1 if terms_changed else 0),
        "terms_changed": terms_changed,
        "published_revision": state.get("published_revision"),
        "release_url": state.get("release_url"),
    }


def _next_manifest_revision(archive_root, minimum_revision=0):
    try:
        state = _manifest_state(archive_root)
        current = max(int(state.get("revision", 0)), int(state.get("published_revision", 0)))
    except (ValueError, TypeError):
        current = 0
    manifests_dir = Path(archive_root) / "manifests"
    if manifests_dir.is_dir():
        for folder in manifests_dir.glob("revision-*"):
            try:
                current = max(current, int(folder.name.removeprefix("revision-")))
            except ValueError:
                continue
    return max(current, int(minimum_revision)) + 1


def build_signed_license_manifest(
    private_key, archive_root, issuer_key_id, terms_version=None, previous_manifest=None,
):
    """Buat manifest publik tanpa PII. Publikasi GitHub dilakukan terpisah."""
    issuer_key_id = normalize_issuer_key_id(issuer_key_id)
    register_signing_key(archive_root, issuer_key_id, private_key)
    entries_by_ref = {}
    previous_revision = 0
    if previous_manifest is not None:
        if (not isinstance(previous_manifest, dict)
                or previous_manifest.get("format") != "bayana-license-manifest"
                or not isinstance(previous_manifest.get("revision"), int)
                or not isinstance(previous_manifest.get("licenses"), list)):
            raise ValueError("Manifest publik terakhir tidak valid; publikasi dibatalkan untuk mencegah kehilangan lisensi lama.")
        previous_revision = previous_manifest["revision"]
        for item in previous_manifest["licenses"]:
            if not isinstance(item, dict) or not isinstance(item.get("license_ref"), str):
                raise ValueError("Entri lisensi pada manifest terakhir tidak valid.")
            license_ref = item["license_ref"]
            if license_ref in entries_by_ref:
                raise ValueError("Manifest terakhir berisi License ID duplikat; publikasi dibatalkan.")
            entries_by_ref[license_ref] = dict(item)
    for customer in list_customers(archive_root):
        current_path = Path(archive_root) / "issued" / customer["license_id"] / "activation.json"
        try:
            activation = read_json(current_path)
        except ValueError:
            continue
        entries_by_ref[license_reference(customer["license_id"])] = {
            "license_ref": license_reference(customer["license_id"]),
            "edition": activation.get("edition"),
            "status": "REVOKED" if customer["status"] == "void" else "VALID",
            "revision": int(activation.get("activation_sequence", 1)),
            "device_ref": activation.get("device_ref") or device_reference(activation.get("device_id")),
            "entitlement_type": activation.get("entitlement_type") or activation.get("license_type", "perpetual"),
            "entitlement_expires_at": activation.get("entitlement_expires_at"),
        }
    entries = list(entries_by_ref.values())
    ensure_terms_archive(archive_root)
    terms = get_terms_archive(archive_root, terms_version or TERMS_VERSION)
    manifest = {
        "format": "bayana-license-manifest",
        "version": 3,
        "revision": _next_manifest_revision(archive_root, previous_revision),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "issuer_key_id": issuer_key_id,
        "validation_policy": dict(MANIFEST_VALIDATION_POLICY),
        "licenses": sorted(entries, key=lambda item: item["license_ref"]),
        "terms": {
            "version": TERMS_VERSION, "sha256": terms["sha256"],
            "text_asset": terms["text"].name, "pdf_asset": terms["pdf"].name,
        },
    }
    signature = base64.b64encode(private_key.sign(canonical_payload(manifest))).decode("ascii")
    return manifest, signature


def verify_signed_license_manifest(manifest, signature, archive_root):
    """Verify a baseline using the public key that signed that manifest."""
    if (not isinstance(manifest, dict)
            or manifest.get("format") != "bayana-license-manifest"
            or not isinstance(manifest.get("licenses"), list)):
        raise ValueError("Manifest publik terakhir tidak valid; publikasi dibatalkan.")
    key_id = normalize_issuer_key_id(manifest.get("issuer_key_id"))
    try:
        trusted_pem_path = Path(__file__).resolve().with_name(f"{key_id}.pem")
        if trusted_pem_path.is_file():
            public_pem = trusted_pem_path.read_bytes()
        else:
            keyring = read_json(signing_keyring_path(archive_root))
            key_record = keyring.get("keys", {}).get(key_id)
            if not key_record or not key_record.get("public_key_pem"):
                raise ValueError
            public_pem = key_record["public_key_pem"].encode("utf-8")
        public_key = serialization.load_pem_public_key(public_pem)
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError(
            f"Public key lama untuk {key_id} tidak tersedia di keyring penerbit. Pulihkan/import public key lama sebelum publikasi."
        ) from exc
    try:
        public_key.verify(base64.b64decode(signature, validate=True), canonical_payload(manifest))
    except (InvalidSignature, ValueError, TypeError) as exc:
        raise ValueError(f"Tanda tangan manifest terakhir tidak valid untuk public key {key_id} di keyring.") from exc


def archive_signed_license_manifest(archive_root, manifest, signature):
    """Simpan pasangan manifest/signature lokal sebelum diunggah ke GitHub."""
    if manifest.get("format") != "bayana-license-manifest" or not isinstance(manifest.get("revision"), int):
        raise ValueError("Manifest lisensi tidak valid untuk diarsipkan.")
    folder = Path(archive_root) / "manifests" / f"revision-{manifest['revision']:06d}"
    if folder.exists():
        raise ValueError("Revision manifest sudah pernah diarsipkan.")
    folder.mkdir(parents=True)
    write_json(folder / "license-manifest.json", manifest)
    (folder / "license-manifest.sig").write_text(signature + "\n", encoding="ascii")
    terms = manifest.get("terms") if isinstance(manifest.get("terms"), dict) else None
    if terms:
        source = get_terms_archive(archive_root, terms.get("version"))
        if source["sha256"] != terms.get("sha256") or source["text"].name != terms.get("text_asset"):
            raise ValueError("Snapshot Terms berubah sebelum manifest diarsipkan.")
        shutil.copy2(source["text"], folder / source["text"].name)
        if source["pdf"].is_file():
            shutil.copy2(source["pdf"], folder / source["pdf"].name)
    state = _manifest_state(archive_root)
    state.update({
        "revision": manifest["revision"], "archived_at": datetime.now(timezone.utc).isoformat(),
        "issuer_key_id": manifest["issuer_key_id"],
    })
    write_json(_manifest_state_path(archive_root), state)
    return folder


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
        raise ValueError("File bukan lisensi BAYANA Nirlaba.")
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
    if int(data.get("format_version", 1)) >= 3:
        required_v3 = {
            "entitlement_type", "entitlement_expires_at", "activation_valid_until",
            "activation_grace_until", "device_ref", "issuer_key_id",
        }
        if not required_v3.issubset(data):
            raise ValueError("Format lisensi v3 tidak lengkap.")
        if data["entitlement_type"] not in {"perpetual", "term", "trial"}:
            raise ValueError("Jenis hak lisensi v3 tidak valid.")
        if data["device_ref"] != device_reference(data["device_id"]):
            raise ValueError("Referensi perangkat pada lisensi v3 tidak sesuai.")
        try:
            activation_end = date.fromisoformat(data["activation_valid_until"])
            activation_grace = date.fromisoformat(data["activation_grace_until"])
            if activation_grace < activation_end:
                raise ValueError("Masa tenggang aktivasi v3 tidak valid.")
            entitlement_end = data.get("entitlement_expires_at")
            if data["entitlement_type"] == "perpetual" and entitlement_end is not None:
                raise ValueError("Lisensi perpetual tidak boleh memiliki tanggal akhir hak.")
            if data["entitlement_type"] != "perpetual" and not entitlement_end:
                raise ValueError("Lisensi berjangka harus memiliki tanggal akhir hak.")
            if entitlement_end:
                date.fromisoformat(entitlement_end)
        except (TypeError, ValueError) as exc:
            raise ValueError("Tanggal lisensi v3 tidak valid.") from exc
    return data


def sign_data(data, private_key):
    data["signature"] = base64.b64encode(private_key.sign(canonical_payload(data))).decode("ascii")
    return data


def issue_activation(private_key, customer_name, device_id, edition="Standard", support_until=None, invoice_number=None,
                     *, license_id=None, valid_from=None, expires_at=None,
                     activation_sequence=1, previous_device_id=None, terms_version=TERMS_VERSION,
                     terms_digest=None, nonprofit_use_confirmed=None,
                     issuer_key_id=DEFAULT_ISSUER_KEY_ID):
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
        "format_version": 3,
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
        # Hak perpetual berbeda dari validasi perangkat. Field v2 (expires_at
        # dan grace_until) dipertahankan agar aplikasi lama tetap dapat
        # membaca paket; aplikasi v3 memakai jendela aktivasi berikut.
        "entitlement_type": "trial" if is_trial else "perpetual",
        "entitlement_expires_at": end.isoformat() if is_trial else None,
        "activation_valid_until": (start + timedelta(days=ACTIVATION_VALIDATION_DAYS)).isoformat(),
        "activation_grace_until": (
            start + timedelta(days=ACTIVATION_VALIDATION_DAYS + ACTIVATION_GRACE_DAYS)
        ).isoformat(),
        "device_ref": device_reference(device_id),
        "issuer_key_id": (issuer_key_id or DEFAULT_ISSUER_KEY_ID).strip(),
        "activation_policy": "periodic-30d-v1",
    }
    # Pernyataan ini ikut ditandatangani bersama data lisensi. Nilai None
    # dipertahankan untuk arsip/lisensi lama yang diterbitkan sebelum kontrol ini.
    if nonprofit_use_confirmed is not None:
        data["nonprofit_use_confirmed"] = bool(nonprofit_use_confirmed)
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
          issued_at TEXT NOT NULL, expires_at TEXT, output_path TEXT, issuer_key_id TEXT
        );
    """)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(customers)")}
    if "void_reason" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN void_reason TEXT")
    if "voided_at" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN voided_at TEXT")
    if "invoice_number" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN invoice_number TEXT")
    if "nonprofit_use_confirmed" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN nonprofit_use_confirmed INTEGER NOT NULL DEFAULT 0")
    if "nonprofit_confirmed_at" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN nonprofit_confirmed_at TEXT")
    issuance_columns = {row["name"] for row in conn.execute("PRAGMA table_info(issuance_log)")}
    if "issuer_key_id" not in issuance_columns:
        conn.execute("ALTER TABLE issuance_log ADD COLUMN issuer_key_id TEXT")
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
        nonprofit_use_confirmed = bool(data.get("nonprofit_use_confirmed"))
        if not nonprofit_use_confirmed and existing:
            nonprofit_use_confirmed = bool(existing["nonprofit_use_confirmed"])
        nonprofit_confirmed_at = (
            now if data.get("nonprofit_use_confirmed") else
            (existing["nonprofit_confirmed_at"] if existing else None)
        )
        conn.execute("""INSERT INTO customers
          (license_id,customer_name,contact_name,email,phone,invoice_number,edition,purchase_date,anniversary,
           active_device_id,activation_sequence,status,notes,nonprofit_use_confirmed,nonprofit_confirmed_at,updated_at)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(license_id) DO UPDATE SET customer_name=excluded.customer_name,
          contact_name=excluded.contact_name,email=excluded.email,phone=excluded.phone,invoice_number=excluded.invoice_number,
          edition=excluded.edition,active_device_id=excluded.active_device_id,
          activation_sequence=excluded.activation_sequence,status='active',notes=excluded.notes,
          nonprofit_use_confirmed=excluded.nonprofit_use_confirmed,
          nonprofit_confirmed_at=COALESCE(excluded.nonprofit_confirmed_at, customers.nonprofit_confirmed_at),
          updated_at=excluded.updated_at""", (
            data["license_id"], data["customer_name"], contact_name, email, phone, invoice_number, data["edition"],
            purchase_date, data["expires_at"], data["device_id"], data["activation_sequence"],
            "active", notes, int(nonprofit_use_confirmed), nonprofit_confirmed_at, now,
        ))
        detail = data.get("correction_reason") if event_type == "correction" else None
        conn.execute("INSERT INTO issuance_log (license_id,event_type,device_id,sequence,issued_at,expires_at,output_path,issuer_key_id) VALUES (?,?,?,?,?,?,?,?)",
                     (data["license_id"], event_type, data["device_id"], data["activation_sequence"], now, data["expires_at"], detail, data.get("issuer_key_id")))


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
        conn.execute("INSERT INTO issuance_log (license_id,event_type,device_id,sequence,issued_at,expires_at,output_path,issuer_key_id) VALUES (?,?,?,?,?,?,?,?)",
                     (license_id, "void", customer["active_device_id"], customer["activation_sequence"], now, customer["anniversary"], reason, None))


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
                     terms_version=TERMS_VERSION, terms_digest=None, issuer_key_id=DEFAULT_ISSUER_KEY_ID):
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
        nonprofit_use_confirmed=current_data.get("nonprofit_use_confirmed"),
        issuer_key_id=issuer_key_id,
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
                  terms_version=TERMS_VERSION, terms_digest=None, issuer_key_id=DEFAULT_ISSUER_KEY_ID):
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
    current_path = Path(archive_root) / "issued" / license_id / "activation.json"
    current_data = read_json(current_path) if current_path.is_file() else {}
    return issue_activation(
        private_key, customer["customer_name"], target_device, customer["edition"],
        license_id=license_id, valid_from=start.isoformat(), expires_at=end.isoformat(),
        activation_sequence=customer["activation_sequence"] + 1,
        previous_device_id=old_device if target_device != old_device else None,
        terms_version=terms_version, terms_digest=terms_digest,
        nonprofit_use_confirmed=current_data.get("nonprofit_use_confirmed"),
        issuer_key_id=issuer_key_id,
    )


def issue_manifest_token_refresh(private_key, archive_root, license_id, *, issuer_key_id=DEFAULT_ISSUER_KEY_ID):
    """Perbarui token validasi perangkat aktif tanpa membuat paket ZIP.

    Hak lisensi, edisi, perangkat, Terms, dan tanggal anniversary dipertahankan.
    Hanya urutan aktivasi dan jendela validasi 30 hari yang diperbarui.
    """
    customer = get_customer(archive_root, license_id)
    if not customer or customer["status"] != "active":
        raise ValueError("Hanya lisensi aktif yang dapat diperbarui token validasinya.")
    if customer["edition"] == "Trial":
        raise ValueError("Token Trial tidak diperbarui melalui manifest. Terbitkan lisensi berbayar setelah pembelian.")
    current_path = Path(archive_root) / "issued" / license_id / "activation.json"
    if not current_path.is_file():
        raise ValueError("File aktivasi aktif tidak ditemukan pada arsip penerbit.")
    current_data = read_json(current_path)
    return issue_activation(
        private_key, customer["customer_name"], customer["active_device_id"], customer["edition"],
        license_id=license_id, valid_from=date.today().isoformat(),
        expires_at=current_data.get("expires_at") or customer["anniversary"],
        activation_sequence=customer["activation_sequence"] + 1,
        support_until=current_data.get("support_until"),
        invoice_number=current_data.get("invoice_number"),
        terms_version=current_data.get("terms_version", TERMS_VERSION),
        terms_digest=current_data.get("terms_hash"),
        nonprofit_use_confirmed=current_data.get("nonprofit_use_confirmed"),
        issuer_key_id=issuer_key_id,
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
