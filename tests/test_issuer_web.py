from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import json
from io import BytesIO

from issuer_service import archive_activation, get_customer, issue_activation, register_activation
from issuer_web import create_web_app, run_license_check
from terms_document import TERMS_VERSION, terms_hash


def test_dashboard_wajib_setup_password_dan_menampilkan_status(tmp_path):
    key = Ed25519PrivateKey.generate()
    activation = issue_activation(
        key, "Pelanggan Web", "DEVICE-WEB", valid_from="2026-01-01", expires_at="2026-12-31",
    )
    register_activation(tmp_path, activation, email="owner@example.test")
    app = create_web_app(tmp_path)
    app.config["TESTING"] = True
    client = app.test_client()

    assert client.get("/").status_code == 302
    response = client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"}, follow_redirects=True)
    assert response.status_code == 200
    assert b"Pelanggan Web" in response.data

    summary = run_license_check(tmp_path)
    assert summary["total"] == 1
    assert (tmp_path / "data" / "last-check.json").exists()


def test_dashboard_dapat_menerbitkan_dan_mengunduh_aktivasi(tmp_path):
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer-private.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))
    app = create_web_app(tmp_path / "archive")
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})

    response = client.post("/issue/activation", data={
        "private_key_path": str(key_path), "private_key_password": "",
        "customer_name": "Pelanggan Browser", "device_id": "DEVICE-BROWSER",
        "edition": "Standard", "contact_name": "Admin", "email": "owner@example.test", "phone": "", "confirmed": "yes", "nonprofit_use_confirmed": "yes",
    })
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    data = json.loads(response.data)
    assert data["device_id"] == "DEVICE-BROWSER"
    assert data["terms_hash"] == terms_hash()
    assert data["terms_package_required"] is True
    assert data["nonprofit_use_confirmed"] is True
    customer = get_customer(tmp_path / "archive", data["license_id"])
    assert customer["nonprofit_use_confirmed"] == 1
    assert customer["nonprofit_confirmed_at"]


def test_dashboard_dapat_membuat_dan_mempublikasikan_manifest(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer-private.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    archive = tmp_path / "archive"
    activation = issue_activation(key, "Panti Manifest", "DEVICE-MANIFEST", issuer_key_id="license-soft-pc")
    archive_activation(activation, archive)
    register_activation(archive, activation, email="owner@example.test")
    app = create_web_app(archive)
    app.config.update(TESTING=True, ISSUER_KEY_ID="license-soft-pc", GITHUB_REPOSITORY="owner/repo")
    captured = {}

    def fake_publish(repository, tag, title, manifest_path, signature_path, extra_assets=None):
        captured.update({"repository": repository, "tag": tag})
        assert manifest_path.is_file() and signature_path.is_file()
        assert any(path.name.startswith("terms-v") for path in (extra_assets or []))
        return "https://github.com/owner/repo/releases/tag/manifest-r000001"

    monkeypatch.setattr("issuer_web.github_cli_ready", lambda: True)
    monkeypatch.setattr("issuer_web.publish_manifest", fake_publish)
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})
    response = client.post("/manifest/publish", data={
        "private_key_path": str(key_path), "private_key_password": "", "confirmed": "yes",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"Manifest revision 000001 dipublikasikan" in response.data
    assert captured == {"repository": "owner/repo", "tag": "manifest-r000001"}


def test_dashboard_token_manual_dialihkan_ke_validasi_otomatis(tmp_path):
    app = create_web_app(tmp_path / "archive")
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})
    response = client.post("/manifest/refresh-token", follow_redirects=True)
    assert response.status_code == 200
    assert b"tidak diperlukan" in response.data


def test_terms_diarsipkan_dan_pdf_dapat_diunduh(tmp_path):
    app = create_web_app(tmp_path / "archive")
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})
    response = client.get("/legal/terms/current.pdf")
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    archived = tmp_path / "archive" / "legal" / f"terms-v{TERMS_VERSION}"
    assert (archived / f"terms-v{TERMS_VERSION}.txt").exists()
    assert (archived / f"terms-v{TERMS_VERSION}.sha256").read_text(encoding="ascii").strip() == terms_hash()


def test_bantuan_penerbit_tersedia_setelah_login(tmp_path):
    app = create_web_app(tmp_path / "archive")
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})
    response = client.get("/help")
    assert response.status_code == 200
    assert b"Koreksi Lisensi" in response.data
    assert b"Pelanggan Trial" in response.data


def test_backup_manual_dan_pemulihan_snapshot(tmp_path):
    archive = tmp_path / "archive"
    destination = tmp_path / "backup-tujuan"
    app = create_web_app(archive)
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})
    response = client.post("/backup", data={"action": "save_destination", "backup_destination": str(destination)}, follow_redirects=True)
    assert b"Lokasi backup disimpan" in response.data
    client.post("/backup", data={"action": "create_backup"}, follow_redirects=True)
    package = next(destination.glob("LicenseSoft-backup-*.zip"))
    marker = archive / "issued" / "ACS-CONTOH" / "activation.json"
    marker.parent.mkdir(parents=True)
    marker.write_text("{}", encoding="utf-8")
    response = client.post("/backup", data={
        "action": "restore", "confirmation": "PULIHKAN",
        "backup_file": (BytesIO(package.read_bytes()), package.name),
    }, content_type="multipart/form-data", follow_redirects=False)
    assert response.status_code == 302
    assert not marker.exists()
    assert list(destination.glob("LicenseSoft-sebelum-pemulihan-*.zip"))


def test_renewal_menyiapkan_draf_gmail_dan_unduhan_json(tmp_path):
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer-private.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    archive = tmp_path / "archive"
    activation = issue_activation(key, "Pelanggan Renewal", "DEVICE-RENEW", license_id="ACS-RENEWTEST")
    register_activation(archive, activation, email="owner@example.test")
    from issuer_service import archive_activation
    archive_activation(activation, archive)
    app = create_web_app(archive)
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})

    response = client.post("/issue/renewal", data={
        "private_key_path": str(key_path), "private_key_password": "", "license_id": "ACS-RENEWTEST",
        "device_id": "", "expires_at": "2028-01-01",
    })
    assert response.status_code == 200
    assert b"Buka Draf Gmail" in response.data
    assert b"owner%40example.test" in response.data
    assert b"Unduh License ZIP" in response.data


def test_aktivasi_mengarsipkan_lampiran_bukti(tmp_path):
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer-private.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    archive = tmp_path / "archive"
    app = create_web_app(archive)
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})
    response = client.post("/issue/activation", data={
        "private_key_path": str(key_path), "private_key_password": "", "customer_name": "Bukti Lampiran",
        "device_id": "DEVICE-BUKTI", "edition": "Standard", "email": "owner@example.test", "phone": "", "confirmed": "yes", "nonprofit_use_confirmed": "yes",
        "attachments": [(BytesIO(b"%PDF-bukti"), "invoice.pdf"), (BytesIO(b"gambar"), "bukti.png")],
    }, content_type="multipart/form-data")
    assert response.status_code == 200
    attachments = list((archive / "issued").glob("ACS-*/attachments/activation-*/*"))
    assert {path.name for path in attachments} >= {"01-invoice.pdf", "02-bukti.png", "manifest.json"}


def test_riwayat_lokasi_private_key_tanpa_password_dapat_dihapus(tmp_path):
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer-private.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    app = create_web_app(tmp_path / "archive")
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})
    client.post("/issue/activation", data={
        "private_key_path": str(key_path), "private_key_password": "", "customer_name": "Riwayat Key",
        "device_id": "DEVICE-HISTORY", "edition": "Standard", "email": "owner@example.test", "confirmed": "yes", "nonprofit_use_confirmed": "yes",
    })
    response = client.get("/")
    assert b"issuer-private.pem" in response.data
    client.post("/settings/private-key-history/clear")
    assert b"issuer-private.pem" not in client.get("/").data


def test_aktivasi_baru_mewajibkan_pernyataan_penggunaan_nirlaba(tmp_path):
    key = Ed25519PrivateKey.generate()
    key_path = tmp_path / "issuer-private.pem"
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    app = create_web_app(tmp_path / "archive")
    app.config["TESTING"] = True
    client = app.test_client()
    client.post("/setup", data={"password": "rahasia-web-123", "confirmation": "rahasia-web-123"})

    response = client.post("/issue/activation", data={
        "private_key_path": str(key_path), "private_key_password": "", "customer_name": "Tanpa Pernyataan",
        "device_id": "DEVICE-NONPROFIT", "edition": "Standard", "email": "owner@example.test", "confirmed": "yes",
    }, follow_redirects=True)

    assert response.status_code == 200
    assert b"lisensi hanya digunakan untuk lembaga nirlaba" in response.data
    assert not list((tmp_path / "archive" / "issued").glob("*/activation.json"))
