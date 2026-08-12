"""Jalankan hanya pada komputer penerbit, bukan pada komputer pelanggan.

Contoh: python tools/generate_license_keypair.py --private-key C:/secure/accounting-soft-license-private.pem
"""
import argparse
import getpass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

parser = argparse.ArgumentParser()
parser.add_argument("--private-key", required=True, help="Lokasi private key PEM di luar repository/paket rilis")
args = parser.parse_args()

password = getpass.getpass("Password untuk mengenkripsi private key: ").encode("utf-8")
if len(password) < 12:
    raise SystemExit("Gunakan password private key minimal 12 karakter.")
if password != getpass.getpass("Ulangi password private key: ").encode("utf-8"):
    raise SystemExit("Password tidak sama. Key tidak dibuat.")

private_key = Ed25519PrivateKey.generate()
path = Path(args.private_key)
path.parent.mkdir(parents=True, exist_ok=True)
path.write_bytes(private_key.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(password),
))
print("PRIVATE KEY TERSIMPAN:", path)
print("\nSALIN PUBLIC KEY BERIKUT KE app/license_public_key.py SEBELUM BUILD RILIS:\n")
print(private_key.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
).decode("utf-8"))
