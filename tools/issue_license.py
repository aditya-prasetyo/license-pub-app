"""Tool internal penerbit untuk membuat license.json bertanda tangan."""
import argparse
import base64
import getpass
import json
import re
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography.hazmat.primitives import serialization

from license_format import APP_ID, canonical_payload
from terms_document import TERMS_VERSION, terms_hash

parser = argparse.ArgumentParser(description="Terbitkan lisensi offline accounting-soft.")
parser.add_argument("--private-key", help="Lokasi private key PEM")
parser.add_argument("--customer", help="Nama organisasi/pelanggan")
parser.add_argument("--device-id", help="Device ID dari halaman aktivasi pelanggan")
parser.add_argument("--output", help="Lokasi file license JSON yang akan dibuat")
parser.add_argument("--edition", default="Standard")
parser.add_argument("--support-until", help="Format YYYY-MM-DD; opsional")
parser.add_argument("--reset-admin-password", action="store_true", help="Terbitkan lisensi recovery password admin")
parser.add_argument("--reset-valid-hours", type=int, default=48, help="Masa berlaku aksi reset (default: 48 jam)")
parser.add_argument("--target-license-id", help="License ID aktivasi asal; wajib untuk recovery")
args = parser.parse_args()


def prompt_required(label, current=None):
    while True:
        value = input(f"{label}{f' [{current}]' if current else ''}: ").strip() or current
        if value:
            return value
        print("Nilai ini wajib diisi.")


def default_output(customer_name):
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "-", customer_name).strip("-") or "pelanggan"
    return f"license-{safe_name}.json"


interactive = not any((args.private_key, args.customer, args.device_id, args.output))
if interactive:
    print("=== Terbitkan Lisensi BAYANA Nirlaba ===")
    print("Masukkan Device ID persis seperti yang tampil di halaman Aktivasi pelanggan.\n")
    args.reset_admin_password = input("Buat recovery password admin? [y/N]: ").strip().lower() == "y"

args.private_key = prompt_required("Lokasi private key", args.private_key)
args.customer = prompt_required("Nama pelanggan/organisasi", args.customer)
args.device_id = prompt_required("Device ID", args.device_id).upper()
args.edition = prompt_required("Edisi lisensi", args.edition)
if args.edition not in {"Basic", "Standard"}:
    raise SystemExit("Edisi lisensi harus Basic atau Standard.")
support_until = input(f"Dukungan hingga YYYY-MM-DD (kosongkan bila tidak ada) [{args.support_until or ''}]: ").strip()
args.support_until = support_until or args.support_until or None
if args.support_until:
    try:
        date.fromisoformat(args.support_until)
    except ValueError:
        raise SystemExit("Format tanggal dukungan harus YYYY-MM-DD.")
args.output = prompt_required("File lisensi output", args.output or default_output(args.customer))

password = getpass.getpass("Password private key (kosongkan jika PEM tanpa enkripsi): ")
private_key = serialization.load_pem_private_key(
    Path(args.private_key).read_bytes(), password=password.encode("utf-8") if password else None,
)
license_data = {
    "app_id": APP_ID, "license_id": f"ACS-{uuid.uuid4().hex[:10].upper()}",
    "customer_name": args.customer, "device_id": args.device_id.upper(), "issued_at": date.today().isoformat(),
    "support_until": args.support_until, "edition": args.edition,
}
if args.reset_admin_password:
    args.target_license_id = prompt_required("License ID aktivasi asal", args.target_license_id).upper()
    if args.reset_valid_hours < 1 or args.reset_valid_hours > 168:
        raise SystemExit("Masa berlaku reset harus antara 1 sampai 168 jam.")
    license_data.update({
        "action": "reset_admin_password",
        "target_license_id": args.target_license_id,
        "reset_id": f"RST-{uuid.uuid4().hex[:12].upper()}",
        "expires_at": (
            datetime.now(timezone.utc) + timedelta(hours=args.reset_valid_hours)
        ).isoformat().replace("+00:00", "Z"),
    })
else:
    start = date.today()
    try:
        end = start.replace(year=start.year + 1)
    except ValueError:
        end = start.replace(year=start.year + 1, day=28)
    license_data.update({
        "format_version": 2,
        "license_type": "perpetual",
        "valid_from": start.isoformat(),
        "expires_at": end.isoformat(),
        "grace_until": (end + timedelta(days=30)).isoformat(),
        "activation_sequence": 1,
        "previous_device_id": None,
        "terms_version": TERMS_VERSION,
        "terms_hash": terms_hash(),
    })
license_data["signature"] = base64.b64encode(private_key.sign(canonical_payload(license_data))).decode("ascii")
Path(args.output).write_text(json.dumps(license_data, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\nLisensi berhasil dibuat: {args.output}")
print(f"Nomor lisensi: {license_data['license_id']}")
if args.reset_admin_password:
    print(f"Recovery ID: {license_data['reset_id']}")
    print(f"Berlaku sampai: {license_data['expires_at']}")
