#!/usr/bin/env bash
# Menjalankan dashboard Flask lokal Penerbit Lisensi pada Linux.
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -x "venv/bin/python" ]; then
  python3 -m venv venv
  venv/bin/python -m pip install -r requirements.txt
fi

echo "License Soft berjalan secara interaktif."
echo "Buka http://127.0.0.1:5100 dan tekan Ctrl+C untuk menghentikan server."
exec venv/bin/python issuer_server.py
