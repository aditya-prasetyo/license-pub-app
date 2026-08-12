import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from issuer_service import (
    archive_activation, archive_recovery, issue_activation, issue_recovery,
    list_licenses, validate_activation,
)


def test_activation_diarsipkan_satu_kali_dan_bisa_diverifikasi(tmp_path):
    key = Ed25519PrivateKey.generate()
    data = issue_activation(key, "PAYDA Kuwarasan", "device-001")
    validate_activation(data, key.public_key())

    first = archive_activation(data, tmp_path)
    second = archive_activation(data, tmp_path)
    assert first == second
    assert json.loads(first.read_text())["license_id"] == data["license_id"]


def test_activation_license_id_sama_tapi_isi_berbeda_ditolak(tmp_path):
    key = Ed25519PrivateKey.generate()
    data = issue_activation(key, "Pelanggan", "DEVICE")
    archive_activation(data, tmp_path)
    changed = dict(data, customer_name="Nama Diubah")
    with pytest.raises(ValueError, match="isi file berbeda"):
        archive_activation(changed, tmp_path)


def test_setiap_recovery_unik_dan_tidak_menimpa(tmp_path):
    key = Ed25519PrivateKey.generate()
    activation = issue_activation(key, "Pelanggan", "DEVICE")
    archive_activation(activation, tmp_path)
    recovery_one = issue_recovery(key, activation, 24)
    recovery_two = issue_recovery(key, activation, 24)
    path_one = archive_recovery(recovery_one, tmp_path)
    path_two = archive_recovery(recovery_two, tmp_path)

    assert recovery_one["reset_id"] != recovery_two["reset_id"]
    assert path_one != path_two
    assert recovery_one["target_license_id"] == activation["license_id"]
    assert list_licenses(tmp_path)[0]["recovery_count"] == 2


def test_file_yang_signature_nya_diubah_ditolak():
    key = Ed25519PrivateKey.generate()
    data = issue_activation(key, "Pelanggan", "DEVICE")
    data["customer_name"] = "Penyerang"
    with pytest.raises(ValueError, match="Signature"):
        validate_activation(data, key.public_key())
