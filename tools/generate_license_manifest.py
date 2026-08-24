"""Buat manifest lisensi bertanda tangan untuk diunggah sebagai GitHub Release.

Token GitHub tidak dipakai oleh tool ini. Manifest selalu dibuat dan diarsipkan
lokal terlebih dahulu agar dapat diperiksa sebelum publikasi.
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from issuer_service import (
    archive_signed_license_manifest, build_signed_license_manifest, load_private_key,
)

parser = argparse.ArgumentParser(description="Buat manifest lisensi BAYANA bertanda tangan.")
parser.add_argument("--archive-root", required=True, help="Folder data License Soft, mis. instance")
parser.add_argument("--private-key", required=True, help="Lokasi private key PEM perangkat penerbit")
parser.add_argument("--key-id", required=True, help="Contoh: license-soft-pc")
args = parser.parse_args()

password = getpass.getpass("Password private key: ")
key = load_private_key(args.private_key, password)
manifest, signature = build_signed_license_manifest(key, args.archive_root, args.key_id)
folder = archive_signed_license_manifest(args.archive_root, manifest, signature)
print("MANIFEST TERSIMPAN:", folder / "license-manifest.json")
print("SIGNATURE TERSIMPAN:", folder / "license-manifest.sig")
print("REVISION:", manifest["revision"])
