"""Dashboard web lokal untuk pemantauan lisensi penerbit."""
import io
import json
import os
import secrets
import shutil
import tempfile
import tomllib
import zipfile
from functools import wraps
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, current_app, flash, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from issuer_service import (
    archive_activation, archive_attachments, archive_recovery, archive_signed_license_manifest, authorize_recovery,
    build_signed_license_manifest, delete_license, get_customer, issue_activation,
    get_active_customer_by_device, issue_correction, issue_manifest_token_refresh, issue_recovery, issue_renewal, list_customers,
    list_license_attachments, list_license_history, load_private_key, read_json, register_activation,
    safe_name, validate_activation, void_license, mark_manifest_published, manifest_publication_status,
    verify_signed_license_manifest,
)
from tools.github_release_cli import github_cli_ready, latest_manifest_release, publish_manifest
from terms_document import (
    TERMS_VERSION, ensure_terms_archive, get_terms_archive, import_terms_text, list_terms_archives,
)


APP_NAME = "AccountingSoftLicenseIssuer"
DATA_DIRECTORY_NAME = "AccountingSoftLicenseIssuer"
PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_FILENAME = "license-soft.toml"
PRIVATE_KEY_HISTORY_LIMIT = 5


def config_path():
    configured = os.environ.get("LICENSE_SOFT_CONFIG", "").strip()
    return Path(configured).expanduser().resolve() if configured else PROJECT_ROOT / CONFIG_FILENAME


def load_runtime_config():
    """Konfigurasi yang aman untuk dipindah antara development dan production.

    Password dashboard tetap tersimpan sebagai hash pada data_dir; private key tidak
    pernah disimpan dalam TOML maupun konfigurasi server.
    """
    default_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / DATA_DIRECTORY_NAME
    values = {
        "mode": "production", "host": "127.0.0.1", "port": 5100, "data_dir": default_dir,
        "issuer_key_id": "license-soft-default", "github_repository": "",
    }
    path = config_path()
    if not path.is_file():
        return values
    try:
        with path.open("rb") as stream:
            config = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise RuntimeError(f"Konfigurasi License Soft tidak dapat dibaca: {path}") from exc
    app_config = config.get("app", {})
    storage_config = config.get("storage", {})
    signing_config = config.get("signing", {})
    github_config = config.get("github", {})
    values["mode"] = str(app_config.get("mode", values["mode"]))
    values["host"] = str(app_config.get("host", values["host"]))
    values["port"] = int(app_config.get("port", values["port"]))
    data_dir = Path(str(storage_config.get("data_dir", values["data_dir"]))).expanduser()
    values["data_dir"] = (path.parent / data_dir).resolve() if not data_dir.is_absolute() else data_dir.resolve()
    values["issuer_key_id"] = str(signing_config.get("key_id", "license-soft-default"))
    values["github_repository"] = str(github_config.get("repository", "")).strip()
    return values


def default_data_dir():
    return load_runtime_config()["data_dir"]


def run_license_check(data_dir):
    rows = list_customers(data_dir)
    summary = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "total": len(rows),
        "due_90": sum(row["renewal_status"] == "90_days" for row in rows),
        "expired": sum(row["renewal_status"] == "expired" for row in rows),
    }
    path = Path(data_dir) / "data" / "last-check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _config_path(archive_root):
    return Path(archive_root) / "data" / "server-config.json"


def _load_config(archive_root):
    path = _config_path(archive_root)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        config = {"secret_key": secrets.token_hex(32), "password_hash": None}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        return config


def _save_config(archive_root, config):
    path = _config_path(archive_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")


def _issued_json(data, filename):
    """Kirim file lisensi ke browser tanpa menyimpan private key di server."""
    payload = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    return send_file(io.BytesIO(payload), as_attachment=True, download_name=filename, mimetype="application/json")


def _issued_package(data, terms_archive, filename):
    from issuer_service import build_license_package
    return send_file(build_license_package(data, terms_archive), as_attachment=True,
                     download_name=filename, mimetype="application/zip")


def _remember_private_key_path(archive_root, path):
    """Simpan lokasi key terakhir saja; bukan password atau isi private key."""
    normalized = str(Path(path).expanduser().resolve())
    config = _load_config(archive_root)
    previous = config.get("private_key_path_history", [])
    if not isinstance(previous, list):
        previous = []
    history = [normalized] + [str(item) for item in previous if str(item).lower() != normalized.lower()]
    config["private_key_path_history"] = history[:PRIVATE_KEY_HISTORY_LIMIT]
    _save_config(archive_root, config)


def _private_key_from_form():
    path = request.form.get("private_key_path", "").strip()
    password = request.form.get("private_key_password", "")
    if not path:
        raise ValueError("Lokasi private key PEM wajib diisi.")
    key = load_private_key(path, password)
    _remember_private_key_path(current_app.config["ARCHIVE_ROOT"], path)
    from issuer_service import register_signing_key
    register_signing_key(
        current_app.config["ARCHIVE_ROOT"], current_app.config["ISSUER_KEY_ID"], key,
    )
    return key


def _activation_from_upload(uploaded):
    """Ambil license.json dari format lama JSON atau paket license.zip."""
    raw = uploaded.read()
    if (uploaded.filename or "").lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as package:
                if "license.json" not in package.namelist():
                    raise ValueError("license.zip tidak berisi license.json.")
                raw = package.read("license.json")
        except zipfile.BadZipFile as exc:
            raise ValueError("license.zip tidak valid.") from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("File lisensi harus berupa JSON valid atau license.zip valid.") from exc
    if not isinstance(data, dict):
        raise ValueError("Isi lisensi tidak valid.")
    return data


def _renewal_gmail_url(email, data):
    """Buat draf Gmail; browser tidak mengizinkan lampiran file otomatis."""
    filename = f"license-{safe_name(data['customer_name'])}-periode-{data['activation_sequence']}.json"
    subject = f"Perpanjangan Lisensi BAYANA Nirlaba — {data['license_id']}"
    body = (
        f"Yth. {data['customer_name']},\n\n"
        "Berikut kami kirimkan file perpanjangan lisensi BAYANA Nirlaba. "
        f"Lisensi berlaku hingga {data['expires_at']}.\n\n"
        f"Silakan unduh dan pasang file {filename} melalui halaman Aktivasi Lisensi di aplikasi.\n\n"
        "Terima kasih.\n"
        "Penerbit Lisensi BAYANA Nirlaba"
    )
    return "https://mail.google.com/mail/?" + urlencode({
        "view": "cm", "fs": "1", "to": email, "su": subject, "body": body,
    })


def create_web_app(data_dir=None):
    archive_root = Path(data_dir or default_data_dir())
    terms_archive = ensure_terms_archive(archive_root)
    config = _load_config(archive_root)
    app = Flask(__name__)
    runtime = load_runtime_config()
    app.config.update(
        SECRET_KEY=config["secret_key"], ARCHIVE_ROOT=archive_root, MAX_CONTENT_LENGTH=50 * 1024 * 1024,
        ISSUER_KEY_ID=runtime["issuer_key_id"], GITHUB_REPOSITORY=runtime["github_repository"],
    )

    @app.after_request
    def log_browser_request(response):
        app.logger.info("%s %s -> %s", request.method, request.path, response.status_code)
        return response

    def backup_destination():
        value = _load_config(archive_root).get("backup_destination", "").strip()
        return Path(value) if value else None

    def validate_backup_destination(value):
        target = Path((value or "").strip()).expanduser()
        if not str(target):
            raise ValueError("Lokasi folder backup wajib diisi.")
        if not target.is_absolute():
            raise ValueError("Gunakan lokasi folder backup absolut, misalnya F:\\Backup\\LicenseSoft.")
        target.mkdir(parents=True, exist_ok=True)
        try:
            target.resolve().relative_to(archive_root.resolve())
        except ValueError:
            return target.resolve()
        raise ValueError("Folder backup tidak boleh berada di dalam folder data License Soft karena dapat membuat backup berulang.")

    def create_backup(*, label="backup"):
        destination = backup_destination()
        if not destination:
            raise ValueError("Atur folder tujuan backup terlebih dahulu.")
        destination.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = destination / f"LicenseSoft-{label}-{timestamp}.zip"
        suffix = 1
        while target.exists():
            target = destination / f"LicenseSoft-{label}-{timestamp}-{suffix}.zip"
            suffix += 1
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("backup-manifest.json", json.dumps({
                "format": "accounting-soft-license-issuer-backup", "version": 1,
                "created_at": datetime.now(timezone.utc).isoformat(), "source": str(archive_root),
            }, indent=2))
            for source in archive_root.rglob("*"):
                if source.is_file():
                    archive.write(source, source.relative_to(archive_root).as_posix())
        return target

    def restore_backup(uploaded):
        if not uploaded or not uploaded.filename:
            raise ValueError("Pilih file backup ZIP terlebih dahulu.")
        raw = uploaded.read()
        try:
            package = zipfile.ZipFile(io.BytesIO(raw))
        except zipfile.BadZipFile as exc:
            raise ValueError("File backup bukan ZIP yang valid.") from exc
        with package:
            names = package.namelist()
            if "backup-manifest.json" not in names:
                raise ValueError("File bukan backup License Soft yang valid.")
            try:
                manifest = json.loads(package.read("backup-manifest.json"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Manifest backup tidak dapat dibaca.") from exc
            if manifest.get("format") != "accounting-soft-license-issuer-backup" or manifest.get("version") != 1:
                raise ValueError("Format backup License Soft tidak didukung.")
            if any(name.startswith("/") or ".." in Path(name).parts for name in names):
                raise ValueError("Isi backup tidak aman.")
            allowed = {"data", "issued", "legal", "logs", "issuer.db", "last-check.json", "server-config.json"}
            if any(Path(name).parts and Path(name).parts[0] not in allowed | {"backup-manifest.json"} for name in names):
                raise ValueError("Backup memuat folder yang tidak dikenali.")
            stage = Path(tempfile.mkdtemp(prefix="license-soft-restore-", dir=str(archive_root.parent)))
            try:
                package.extractall(stage)
                # Snapshot sebelum menimpa data, agar pemulihan dapat dibatalkan secara manual.
                create_backup(label="sebelum-pemulihan")
                for name in allowed:
                    source = stage / name
                    target = archive_root / name
                    if target.is_dir():
                        shutil.rmtree(target)
                    elif target.exists():
                        target.unlink()
                    if not source.exists():
                        continue
                    if source.is_dir():
                        shutil.copytree(source, target)
                    else:
                        shutil.copy2(source, target)
            finally:
                shutil.rmtree(stage, ignore_errors=True)

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            current = _load_config(archive_root)
            if not current.get("password_hash"):
                return redirect(url_for("setup"))
            if not session.get("authenticated"):
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        current = _load_config(archive_root)
        if current.get("password_hash"):
            return redirect(url_for("login"))
        if request.method == "POST":
            password = request.form.get("password", "")
            confirmation = request.form.get("confirmation", "")
            if len(password) < 10:
                flash("Password minimal 10 karakter.", "danger")
            elif password != confirmation:
                flash("Konfirmasi password tidak cocok.", "danger")
            else:
                current["password_hash"] = generate_password_hash(password)
                _save_config(archive_root, current)
                session["authenticated"] = True
                return redirect(url_for("dashboard"))
        return render_template("web/auth.html", mode="setup")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        current = _load_config(archive_root)
        if not current.get("password_hash"):
            return redirect(url_for("setup"))
        if request.method == "POST" and check_password_hash(current["password_hash"], request.form.get("password", "")):
            session["authenticated"] = True
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            flash("Password salah.", "danger")
        return render_template("web/auth.html", mode="login")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def dashboard():
        all_customers = list_customers(archive_root)
        search = request.args.get("q", "").strip().lower()
        status = request.args.get("status", "").strip()
        filtered_customers = [row for row in all_customers if (not search or search in row["customer_name"].lower() or search in row["license_id"].lower()) and (not status or row["renewal_status"] == status)]
        page = max(1, request.args.get("page", 1, type=int))
        page_size = 20
        total_pages = max(1, (len(filtered_customers) + page_size - 1) // page_size)
        page = min(page, total_pages)
        customers = filtered_customers[(page - 1) * page_size:page * page_size]
        last_check = None
        try:
            last_check = json.loads((archive_root / "data" / "last-check.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
        return render_template(
            "web/dashboard_shell.html", customers=customers, customer_total=len(all_customers), last_check=last_check,
            archive_root=archive_root, terms_version=TERMS_VERSION,
            terms_list=list_terms_archives(archive_root), search=search, status_filter=status,
            customer_page=page, customer_total_pages=total_pages,
            private_key_paths=_load_config(archive_root).get("private_key_path_history", []),
            github_repository=current_app.config.get("GITHUB_REPOSITORY", ""),
            github_cli_ready=github_cli_ready(),
            manifest_status=manifest_publication_status(archive_root),
        )

    @app.post("/settings/private-key-history/clear")
    @login_required
    def clear_private_key_history():
        current = _load_config(archive_root)
        current.pop("private_key_path_history", None)
        _save_config(archive_root, current)
        flash("Riwayat lokasi private key dihapus. Password dan isi key tidak pernah disimpan.", "success")
        return redirect(url_for("dashboard"))

    @app.get("/help")
    @login_required
    def help_center():
        return render_template("web/help.html", archive_root=archive_root)

    @app.route("/backup", methods=["GET", "POST"])
    @login_required
    def backup_center():
        if request.method == "POST":
            action = request.form.get("action")
            try:
                if action == "save_destination":
                    target = validate_backup_destination(request.form.get("backup_destination"))
                    current = _load_config(archive_root)
                    current["backup_destination"] = str(target)
                    _save_config(archive_root, current)
                    flash("Lokasi backup disimpan.", "success")
                elif action == "create_backup":
                    target = create_backup()
                    flash(f"Backup berhasil dibuat: {target}", "success")
                elif action == "restore":
                    if request.form.get("confirmation") != "PULIHKAN":
                        raise ValueError("Ketik PULIHKAN sebagai konfirmasi sebelum memulihkan backup.")
                    restore_backup(request.files.get("backup_file"))
                    session.clear()
                    flash("Data dipulihkan. Login kembali untuk memakai konfigurasi dari backup.", "success")
                    return redirect(url_for("login"))
                else:
                    raise ValueError("Aksi backup tidak dikenal.")
            except Exception as exc:
                flash(str(exc), "danger")
            return redirect(url_for("backup_center"))
        destination = backup_destination()
        files = []
        if destination and destination.is_dir():
            files = sorted(destination.glob("LicenseSoft-*.zip"), key=lambda item: item.stat().st_mtime, reverse=True)[:20]
        return render_template("web/backup.html", archive_root=archive_root, destination=destination, files=files)

    @app.get("/customers/<license_id>")
    @login_required
    def customer_detail(license_id):
        customer = get_customer(archive_root, license_id)
        if not customer:
            return "Pelanggan tidak ditemukan.", 404
        return render_template("web/customer_detail_shell.html", customer=customer,
                               history=list_license_history(archive_root, license_id),
                               attachments=list_license_attachments(archive_root, license_id),
                               terms_list=list_terms_archives(archive_root))

    @app.post("/customers/<license_id>/delete")
    @login_required
    def delete_customer_license(license_id):
        try:
            delete_license(archive_root, license_id, request.form.get("confirmation", ""))
            flash(f"Lisensi {license_id} beserta arsip penerbitnya telah dihapus.", "success")
        except Exception as exc:
            flash(str(exc), "danger")
            return redirect(url_for("customer_detail", license_id=license_id))
        return redirect(url_for("dashboard"))

    @app.post("/legal/terms/upload")
    @login_required
    def upload_terms():
        uploaded = request.files.get("terms_file")
        if not uploaded or not uploaded.filename:
            flash("Pilih file terms-vX.txt terlebih dahulu.", "danger")
        else:
            try:
                item = import_terms_text(uploaded, archive_root)
                flash(f"Terms v{item['version']} disimpan. SHA-256: {item['sha256']}", "success")
            except Exception as exc:
                flash(str(exc), "danger")
        return redirect(url_for("dashboard"))

    @app.get("/legal/terms/<version>")
    @login_required
    def view_terms(version):
        try:
            item = get_terms_archive(archive_root, version)
        except ValueError:
            return "Dokumen Terms tidak ditemukan.", 404
        return render_template("web/terms_view.html", item=item)

    @app.get("/legal/terms/<version>/download.txt")
    @login_required
    def download_terms_text(version):
        try: item = get_terms_archive(archive_root, version)
        except ValueError: return "Dokumen Terms tidak ditemukan.", 404
        return send_file(item["text"], as_attachment=True, download_name=item["text"].name, mimetype="text/plain; charset=utf-8")

    @app.get("/legal/terms/current.pdf")
    @login_required
    def download_terms_pdf():
        return send_file(terms_archive["pdf"], as_attachment=True,
                         download_name=f"Syarat-dan-Ketentuan-Lisensi-BAYANA-Nirlaba-v{TERMS_VERSION}.pdf",
                         mimetype="application/pdf")

    @app.post("/check")
    @login_required
    def check_now():
        summary = run_license_check(archive_root)
        flash(f"Pemeriksaan selesai: {summary['due_90']} mendekati jatuh tempo, {summary['expired']} kedaluwarsa.", "success")
        return redirect(url_for("dashboard"))

    @app.post("/manifest/publish")
    @login_required
    def publish_manifest_from_dashboard():
        """Buat revision baru lalu publikasikan memakai sesi GitHub CLI lokal."""
        try:
            if request.form.get("confirmed") != "yes":
                raise ValueError("Centang konfirmasi setelah memeriksa ringkasan publikasi manifest.")
            repository = current_app.config.get("GITHUB_REPOSITORY", "").strip()
            if not repository:
                raise ValueError("Repository GitHub manifest belum diatur pada license-soft.toml.")
            if not github_cli_ready():
                raise ValueError(
                    "GitHub CLI belum siap. Jalankan 'gh auth login' pada perangkat penerbit, "
                    "lalu buka ulang License Soft."
                )
            key = _private_key_from_form()
            latest_release = latest_manifest_release(repository)
            previous_manifest = None
            if latest_release:
                _, previous_manifest, previous_signature = latest_release
                verify_signed_license_manifest(previous_manifest, previous_signature, archive_root)
            manifest, signature = build_signed_license_manifest(
                key, archive_root, current_app.config["ISSUER_KEY_ID"],
                request.form.get("terms_version") or None, previous_manifest=previous_manifest,
            )
            folder = archive_signed_license_manifest(archive_root, manifest, signature)
            tag = f"manifest-r{manifest['revision']:06d}"
            release_url = publish_manifest(
                repository, tag, "Manifest Lisensi BAYANA",
                folder / "license-manifest.json", folder / "license-manifest.sig",
                sorted(folder.glob("terms-v*.txt")) + sorted(folder.glob("terms-v*.pdf")),
            )
            mark_manifest_published(archive_root, manifest, release_url)
            flash(
                f"Manifest revision {manifest['revision']:06d} dipublikasikan. Release: {release_url}",
                "success",
            )
        except Exception as exc:
            flash(str(exc), "danger")
        return redirect(url_for("dashboard"))

    @app.post("/manifest/refresh-token")
    @login_required
    def refresh_token_and_publish_manifest():
        flash(
            "Pembaruan token manual tidak diperlukan. BAYANA memvalidasi manifest yang sama secara otomatis saat online. "
            "Publikasikan manifest hanya bila ada perubahan lisensi, pencabutan, atau Syarat dan Ketentuan.",
            "info",
        )
        return redirect(url_for("dashboard"))

    @app.post("/issue/activation")
    @login_required
    def issue_new_activation():
        try:
            if request.form.get("confirmed") != "yes":
                raise ValueError("Centang konfirmasi setelah memeriksa data penerbitan.")
            if request.form.get("nonprofit_use_confirmed") != "yes":
                raise ValueError("Centang pernyataan bahwa lisensi hanya digunakan untuk lembaga nirlaba.")
            key = _private_key_from_form()
            selected_terms = request.form.get("terms_version") or list_terms_archives(archive_root)[0]["version"]
            terms = get_terms_archive(archive_root, selected_terms)
            device_id = request.form.get("device_id", "").strip().upper()
            edition = request.form.get("edition", "Standard")
            active = get_active_customer_by_device(archive_root, device_id)
            event_type = "new"
            issue_options = {}
            if active:
                if active["edition"] == "Trial" and edition != "Trial":
                    # Pembelian setelah trial meneruskan License ID yang sama.
                    event_type = "upgrade"
                    issue_options = {"license_id": active["license_id"], "activation_sequence": active["activation_sequence"] + 1}
                else:
                    raise ValueError(
                        f"Device ID sudah memiliki lisensi aktif ({active['license_id']}, {active['edition']}). "
                        "Gunakan Renewal / Pindah Device atau Perbarui Lisensi."
                    )
            data = issue_activation(
                key,
                request.form.get("customer_name", ""),
                device_id, edition,
                request.form.get("support_until", "").strip() or None,
                request.form.get("invoice_number", "").strip() or None,
                terms_version=terms["version"], terms_digest=terms["sha256"],
                nonprofit_use_confirmed=True, issuer_key_id=current_app.config["ISSUER_KEY_ID"], **issue_options,
            )
            archive_attachments(
                request.files.getlist("attachments"), archive_root, data["license_id"], "activation",
                data["activation_sequence"],
            )
            archive_activation(data, archive_root)
            register_activation(
                archive_root, data,
                contact_name=request.form.get("contact_name", "").strip(),
                invoice_number=data.get("invoice_number"),
                email=request.form.get("email", "").strip(),
                phone=request.form.get("phone", "").strip(),
                event_type=event_type,
            )
            # Aktivasi normal cukup JSON. BAYANA akan mengambil Terms yang
            # terikat manifest saat perangkat online; ZIP dipertahankan untuk
            # skenario aktivasi offline.
            return _issued_json(data, f"license-{safe_name(data['customer_name'])}.json")
        except Exception as exc:
            flash(str(exc), "danger")
            return redirect(url_for("dashboard"))

    @app.post("/issue/renewal")
    @login_required
    def issue_license_renewal():
        try:
            key = _private_key_from_form()
            selected_terms = request.form.get("terms_version") or list_terms_archives(archive_root)[0]["version"]
            terms = get_terms_archive(archive_root, selected_terms)
            data = issue_renewal(
                key, archive_root, request.form.get("license_id", "").strip(),
                request.form.get("device_id", "").strip() or None,
                request.form.get("expires_at", "").strip() or None,
                terms_version=terms["version"], terms_digest=terms["sha256"],
                issuer_key_id=current_app.config["ISSUER_KEY_ID"],
            )
            archive_attachments(
                request.files.getlist("attachments"), archive_root, data["license_id"], "renewal",
                data["activation_sequence"],
            )
            archive_activation(data, archive_root)
            register_activation(
                archive_root, data,
                event_type="transfer" if data.get("previous_device_id") else "renewal",
            )
            customer = get_customer(archive_root, data["license_id"])
            filename = f"license-{safe_name(data['customer_name'])}-periode-{data['activation_sequence']}.zip"
            return render_template(
                "web/renewal_ready_zip.html", data=data, filename=filename,
                email=(customer or {}).get("email", ""),
                download_url=url_for(
                    "download_activation", license_id=data["license_id"],
                    sequence=data["activation_sequence"], device_id=safe_name(data["device_id"]),
                ),
                gmail_url=_renewal_gmail_url((customer or {}).get("email", ""), data)
                if (customer or {}).get("email", "") else None,
            )
        except Exception as exc:
            flash(str(exc), "danger")
            return redirect(url_for("dashboard"))

    @app.post("/issue/correction")
    @login_required
    def issue_license_correction():
        try:
            if request.form.get("confirmed") != "yes":
                raise ValueError("Centang konfirmasi setelah memeriksa data pembaruan.")
            key = _private_key_from_form()
            selected_terms = request.form.get("terms_version") or list_terms_archives(archive_root)[0]["version"]
            terms = get_terms_archive(archive_root, selected_terms)
            data = issue_correction(
                key, archive_root, request.form.get("license_id", "").strip(),
                customer_name=request.form.get("customer_name", "").strip() or None,
                device_id=request.form.get("device_id", "").strip() or None,
                expires_at=request.form.get("expires_at", "").strip() or None,
                support_until=request.form.get("support_until", "").strip() or None,
                invoice_number=request.form.get("invoice_number", "").strip() or None, reason=request.form.get("reason", ""),
                edition=request.form.get("edition", "").strip() or None,
                terms_version=terms["version"], terms_digest=terms["sha256"],
                issuer_key_id=current_app.config["ISSUER_KEY_ID"],
            )
            archive_attachments(request.files.getlist("attachments"), archive_root, data["license_id"], "correction", data["activation_sequence"])
            archive_activation(data, archive_root)
            register_activation(
                archive_root, data,
                contact_name=request.form.get("contact_name", "").strip() or None,
                email=request.form.get("email", "").strip() or None,
                phone=request.form.get("phone", "").strip() or None,
                invoice_number=data.get("invoice_number"),
                event_type="correction",
            )
            return _issued_package(data, terms, f"license-{safe_name(data['customer_name'])}-pembaruan-{data['activation_sequence']}.zip")
        except Exception as exc:
            flash(str(exc), "danger")
            return redirect(url_for("dashboard"))

    @app.post("/customers/<license_id>/void")
    @login_required
    def void_customer_license(license_id):
        try:
            void_license(archive_root, license_id, request.form.get("reason", ""))
            flash("Lisensi ditandai Void. Status ini hanya berlaku pada arsip penerbit; file offline yang sudah dibagikan tidak dapat dicabut jarak jauh.", "success")
        except Exception as exc:
            flash(str(exc), "danger")
        return redirect(url_for("customer_detail", license_id=license_id))

    @app.get("/issued/<license_id>/activation/<int:sequence>")
    @login_required
    def download_activation(license_id, sequence):
        device_id = request.args.get("device_id", "")
        if safe_name(license_id) != license_id or safe_name(device_id) != device_id:
            return "File lisensi tidak ditemukan.", 404
        path = archive_root / "issued" / license_id / "activations" / f"{sequence:04d}-{device_id}.json"
        try:
            path.resolve().relative_to((archive_root / "issued").resolve())
        except ValueError:
            return "File lisensi tidak ditemukan.", 404
        if not path.is_file():
            return "File lisensi tidak ditemukan.", 404
        try:
            data = read_json(path)
            terms = get_terms_archive(archive_root, data["terms_version"])
            return _issued_package(data, terms, f"license-{safe_name(data['customer_name'])}-periode-{sequence}.zip")
        except ValueError as exc:
            return str(exc), 404

    @app.post("/issue/recovery")
    @login_required
    def issue_password_recovery():
        try:
            if request.form.get("contact_verified") != "yes":
                raise ValueError("Centang konfirmasi bahwa kontak pelanggan sudah diverifikasi.")
            uploaded = request.files.get("activation_file")
            if not uploaded or not uploaded.filename:
                raise ValueError("Pilih file aktivasi JSON dari pelanggan.")
            activation_data = _activation_from_upload(uploaded)
            key = _private_key_from_form()
            activation = validate_activation(activation_data, key.public_key())
            authorize_recovery(archive_root, activation)
            archive_activation(activation, archive_root)
            recovery = issue_recovery(key, activation, request.form.get("valid_hours", 24))
            archive_recovery(recovery, archive_root)
            return _issued_json(recovery, f"recovery-{safe_name(activation['customer_name'])}-{recovery['reset_id']}.json")
        except Exception as exc:
            flash(str(exc), "danger")
            return redirect(url_for("dashboard"))

    @app.post("/startup/<action>")
    @login_required
    def startup(action):
        # Endpoint kompatibilitas untuk template lama; fitur Startup Windows telah dihapus.
        flash("Startup Windows tidak lagi tersedia. Jalankan License Soft dari terminal saat diperlukan.", "danger")
        return redirect(url_for("dashboard"))

    return app
