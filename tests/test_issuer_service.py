import base64
import json
from datetime import date, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tools.license_format import canonical_payload

from issuer_service import (
    archive_activation, archive_recovery, issue_activation, issue_recovery,
    issue_correction, issue_manifest_token_refresh, issue_renewal, list_licenses, validate_activation, register_activation,
    archive_signed_license_manifest, build_signed_license_manifest, delete_license, get_customer,
    license_reference, list_license_history, register_signing_key, void_license,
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


def test_lisensi_perpetual_mempertahankan_field_aktivasi_legacy():
    key = Ed25519PrivateKey.generate()
    data = issue_activation(key, "Pelanggan", "DEVICE", valid_from="2026-01-01", expires_at="2026-12-31")
    assert data["license_type"] == "perpetual"
    assert data["format_version"] == 3
    assert data["grace_until"] == "2027-01-30"
    assert data["activation_sequence"] == 1
    validate_activation(data, key.public_key())


def test_lisensi_v3_memisahkan_hak_perpetual_dan_token_aktivasi():
    key = Ed25519PrivateKey.generate()
    data = issue_activation(
        key, "Pelanggan", "DEVICE-V3", valid_from="2026-01-01", expires_at="2027-01-01",
        issuer_key_id="license-soft-pc",
    )

    assert data["format_version"] == 3
    assert data["license_type"] == "perpetual"  # kompatibilitas paket lama
    assert data["entitlement_type"] == "perpetual"
    assert data["entitlement_expires_at"] is None
    assert data["activation_valid_until"] == "2026-01-31"
    assert data["activation_grace_until"] == "2026-03-02"
    assert data["device_ref"].startswith("sha256:")
    assert data["issuer_key_id"] == "license-soft-pc"
    validate_activation(data, key.public_key())


def test_lisensi_v3_menolak_device_ref_yang_tidak_cocok():
    key = Ed25519PrivateKey.generate()
    data = issue_activation(key, "Pelanggan", "DEVICE-V3")
    data["device_ref"] = "sha256:palsu"
    signed = key.sign(__import__("tools.license_format", fromlist=["canonical_payload"]).canonical_payload(data))
    data["signature"] = __import__("base64").b64encode(signed).decode("ascii")
    with pytest.raises(ValueError, match="Referensi perangkat"):
        validate_activation(data, key.public_key())


def test_keyring_mencatat_public_key_dan_audit_key_id_penerbit(tmp_path):
    key = Ed25519PrivateKey.generate()
    item = register_signing_key(tmp_path, "license-soft-pc", key)
    assert item["fingerprint"].startswith("sha256:")
    assert "BEGIN PUBLIC KEY" in item["public_key_pem"]

    data = issue_activation(key, "Pelanggan", "DEVICE-KEY", issuer_key_id="license-soft-pc")
    register_activation(tmp_path, data, email="owner@example.test")
    history = list_license_history(tmp_path, data["license_id"])
    assert history[0]["issuer_key_id"] == "license-soft-pc"


def test_keyring_menolak_key_lain_pada_key_id_yang_sama(tmp_path):
    register_signing_key(tmp_path, "license-soft-pc", Ed25519PrivateKey.generate())
    with pytest.raises(ValueError, match="public key lain"):
        register_signing_key(tmp_path, "license-soft-pc", Ed25519PrivateKey.generate())


def test_manifest_signed_tidak_memuat_pii_dan_revision_naik(tmp_path):
    key = Ed25519PrivateKey.generate()
    activation = issue_activation(key, "Nama Panti Tidak Boleh Publik", "DEVICE-MANIFEST", issuer_key_id="license-soft-pc")
    archive_activation(activation, tmp_path)
    register_activation(tmp_path, activation, email="rahasia@example.test", phone="08123456789")

    manifest, signature = build_signed_license_manifest(key, tmp_path, "license-soft-pc")
    key.public_key().verify(base64.b64decode(signature), canonical_payload(manifest))
    assert manifest["licenses"] == [{
        "license_ref": license_reference(activation["license_id"]), "edition": "Standard", "status": "VALID",
        "revision": 1, "device_ref": activation["device_ref"], "entitlement_type": "perpetual",
        "entitlement_expires_at": None,
    }]
    assert manifest["version"] == 3
    assert manifest["validation_policy"] == {
        "mode": "client-online-check-30d-v1", "valid_days": 30, "grace_days": 30,
    }
    assert "Nama Panti" not in json.dumps(manifest)
    folder = archive_signed_license_manifest(tmp_path, manifest, signature)
    assert (folder / "license-manifest.sig").read_text(encoding="ascii").strip() == signature

    second, _ = build_signed_license_manifest(key, tmp_path, "license-soft-pc")
    assert second["revision"] == 2


def test_renewal_dan_pindah_device_mempertahankan_license_id(tmp_path):
    key = Ed25519PrivateKey.generate()
    first = issue_activation(key, "Pelanggan", "DEVICE-A", valid_from="2025-01-01", expires_at="2026-01-01")
    archive_activation(first, tmp_path)
    register_activation(tmp_path, first, email="owner@example.test")

    renewal = issue_renewal(key, tmp_path, first["license_id"], "DEVICE-B", "2027-01-01")
    assert renewal["license_id"] == first["license_id"]
    assert renewal["activation_sequence"] == 2
    assert renewal["previous_device_id"] == "DEVICE-A"
    archive_activation(renewal, tmp_path)
    register_activation(tmp_path, renewal, event_type="transfer")
    customer = get_customer(tmp_path, first["license_id"])
    assert customer["active_device_id"] == "DEVICE-B"
    assert customer["email"] == "owner@example.test"
    assert len(list((tmp_path / "issued" / first["license_id"] / "activations").glob("*.json"))) == 2


def test_trial_berlaku_30_hari_dan_tidak_dapat_renewal(tmp_path):
    key = Ed25519PrivateKey.generate()
    trial = issue_activation(key, "Pelanggan Trial", "DEVICE-TRIAL", edition="Trial", valid_from="2026-01-01")
    assert trial["license_type"] == "trial"
    assert trial["expires_at"] == "2026-01-31"
    register_activation(tmp_path, trial, email="trial@example.test")
    with pytest.raises(ValueError, match="Trial"):
        issue_renewal(key, tmp_path, trial["license_id"])


def test_koreksi_dan_void_tercatat_di_registry(tmp_path):
    key = Ed25519PrivateKey.generate()
    activation = issue_activation(key, "Pelanggan Koreksi", "DEVICE-KOREKSI", valid_from="2026-01-01", expires_at="2026-12-31")
    register_activation(tmp_path, activation, email="owner@example.test")
    correction = issue_correction(key, tmp_path, activation["license_id"], customer_name="Nama Koreksi", device_id="DEVICE-KOREKSI-B", expires_at="2027-01-31", reason="Tanggal dan edisi salah input", edition="Basic")
    assert correction["license_id"] == activation["license_id"]
    assert correction["activation_sequence"] == 2
    assert correction["correction_reason"] == "Tanggal dan edisi salah input"
    assert correction["edition"] == "Basic"
    assert correction["customer_name"] == "Nama Koreksi"
    assert correction["device_id"] == "DEVICE-KOREKSI-B"
    register_activation(tmp_path, correction, event_type="correction")
    void_license(tmp_path, activation["license_id"], "Belum dikirim")
    assert get_customer(tmp_path, activation["license_id"])["status"] == "void"


def test_hapus_lisensi_memerlukan_konfirmasi_license_id(tmp_path):
    key = Ed25519PrivateKey.generate()
    activation = issue_activation(key, "Pelanggan Hapus", "DEVICE-HAPUS")
    archive_activation(activation, tmp_path)
    register_activation(tmp_path, activation, email="owner@example.test")
    with pytest.raises(ValueError, match="Konfirmasi tidak cocok"):
        delete_license(tmp_path, activation["license_id"], "SALAH")
    assert get_customer(tmp_path, activation["license_id"])
    delete_license(tmp_path, activation["license_id"], activation["license_id"])
    assert get_customer(tmp_path, activation["license_id"]) is None
    assert not (tmp_path / "issued" / activation["license_id"]).exists()
    assert activation["license_id"] in (tmp_path / "data" / "deletion-log.jsonl").read_text(encoding="utf-8")
