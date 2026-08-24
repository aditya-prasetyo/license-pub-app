#!/usr/bin/env bash
# Menjalankan dashboard Flask lokal Penerbit Lisensi pada Linux.
set -euo pipefail

cd "$(dirname "$0")"

if [ -x "venv/Scripts/python.exe" ]; then
  PYTHON_BIN="venv/Scripts/python.exe"
elif [ -x "venv/bin/python" ]; then
  PYTHON_BIN="venv/bin/python"
else
  python3 -m venv venv
  PYTHON_BIN="venv/bin/python"
  "$PYTHON_BIN" -m pip install -r requirements.txt
fi

echo "License Soft berjalan secara interaktif."
echo "Buka http://127.0.0.1:5100 dan tekan Ctrl+C untuk menghentikan server."
exec "$PYTHON_BIN" issuer_server.py
