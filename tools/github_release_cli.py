"""Operasi GitHub Release menggunakan sesi lokal GitHub CLI (``gh``)."""

from __future__ import annotations

import shutil
import json
import re
import subprocess
import tempfile
from pathlib import Path


def _run_gh(arguments, *, timeout=180):
    executable = shutil.which("gh")
    if not executable:
        raise RuntimeError("GitHub CLI (gh) tidak ditemukan. Pasang gh lalu jalankan 'gh auth login'.")
    result = subprocess.run([executable, *arguments], text=True, capture_output=True, timeout=timeout, check=False)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip() or f"keluar dengan kode {result.returncode}"
        raise RuntimeError(f"GitHub CLI gagal: {detail}")
    return result.stdout.strip()


def github_cli_ready():
    try:
        _run_gh(["auth", "status"], timeout=15)
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return False
    return True


def latest_manifest_release(repository):
    """Download the newest numbered manifest release and its signature."""
    releases = json.loads(_run_gh([
        "release", "list", "--repo", repository, "--limit", "100", "--json", "tagName",
    ], timeout=30) or "[]")
    candidates = []
    for release in releases:
        match = re.fullmatch(r"manifest-r(\d+)", str(release.get("tagName", "")))
        if match:
            candidates.append((int(match.group(1)), release["tagName"]))
    if not candidates:
        return None
    _, tag = max(candidates)
    with tempfile.TemporaryDirectory(prefix="license-manifest-") as temp_dir:
        _run_gh([
            "release", "download", tag, "--repo", repository,
            "--pattern", "license-manifest.json", "--pattern", "license-manifest.sig",
            "--dir", temp_dir,
        ], timeout=60)
        directory = Path(temp_dir)
        manifest = json.loads((directory / "license-manifest.json").read_text(encoding="utf-8"))
        signature = (directory / "license-manifest.sig").read_text(encoding="ascii").strip()
    return tag, manifest, signature


def publish_manifest(repository, tag, title, manifest_path, signature_path, extra_assets=None):
    """Buat/lanjutkan release, termasuk bila unggahan sebelumnya terputus."""
    assets = [Path(manifest_path), Path(signature_path), *(extra_assets or ())]
    missing = [str(path) for path in assets if not path.is_file()]
    if missing:
        raise RuntimeError("Aset manifest tidak ditemukan: " + ", ".join(missing))
    asset_names = [str(path) for path in assets]
    try:
        release_url = _run_gh(["release", "view", tag, "--repo", repository, "--json", "url", "--jq", ".url"], timeout=30)
    except RuntimeError as exc:
        if "not found" not in str(exc).lower():
            raise
        release_url = _run_gh([
            "release", "create", tag, *asset_names, "--repo", repository,
            "--title", title, "--notes", "Manifest status lisensi BAYANA bertanda tangan.",
        ])
    else:
        _run_gh(["release", "upload", tag, *asset_names, "--repo", repository, "--clobber"])
    return release_url or f"https://github.com/{repository}/releases/tag/{tag}"
