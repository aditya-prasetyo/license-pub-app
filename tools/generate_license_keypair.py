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
parser.add_argument("--key-id", required=True, help="Contoh: license-soft-pc atau license-soft-laptop")
parser.add_argument("--public-key", help="Lokasi output public key PEM (aman untuk dibagikan ke aplikasi)")
args = parser.parse_args()

if not __import__("re").fullmatch(r"[a-z0-9][a-z0-9_-]{2,63}", args.key_id):
    raise SystemExit("Key ID hanya boleh huruf kecil, angka, tanda hubung, atau underscore (3–64 karakter).")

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
public_pem = private_key.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
)
if args.public_key:
    public_path = Path(args.public_key)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.write_bytes(public_pem)
    print("PUBLIC KEY TERSIMPAN:", public_path)
print("PRIVATE KEY TERSIMPAN:", path)
print("KEY ID:", args.key_id)
print("\nSALIN PUBLIC KEY BERIKUT KE app/license_public_key.py SEBELUM BUILD RILIS:\n")
print(public_pem.decode("utf-8"))
