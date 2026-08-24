"""Unggah manifest ke GitHub Release melalui GitHub CLI perangkat penerbit.

Autentikasi memakai ``gh auth login``. Tool tidak membaca atau menyimpan PAT.
"""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


API_ROOT = "https://api.github.com"


def _request(url, token, *, method="GET", payload=None, accept="application/vnd.github+json"):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(url, data=body, method=method)
    request.add_header("Accept", accept)
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    if body is not None:
        request.add_header("Content-Type", "application/json")
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _upload_asset(url, token, path):
    raw = Path(path).read_bytes()
    target = f"{url}?name={quote(Path(path).name)}"
    request = Request(target, data=raw, method="POST")
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    request.add_header("Content-Type", "application/octet-stream")
    with urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def publish(repository, tag, title, manifest_path, signature_path, token, extra_assets=None):
    """Buat/ambil Release berdasarkan tag lalu unggah dua aset manifest."""
    release_url = f"{API_ROOT}/repos/{repository}/releases/tags/{quote(tag)}"
    try:
        release = _request(release_url, token)
    except HTTPError as exc:
        if exc.code != 404:
            raise RuntimeError(f"GitHub menolak pembacaan Release: HTTP {exc.code}.") from exc
        release = _request(
            f"{API_ROOT}/repos/{repository}/releases", token, method="POST",
            payload={
                "tag_name": tag,
                "name": title,
                "body": "Manifest status lisensi BAYANA bertanda tangan.",
                "draft": False,
                "prerelease": False,
            },
        )
    upload_url = release["upload_url"].split("{")[0]
    existing = {item["name"] for item in release.get("assets", [])}
    for path in (manifest_path, signature_path, *(extra_assets or ())):
        name = Path(path).name
        if name in existing:
            raise RuntimeError(
                f"Aset {name} sudah ada pada Release {tag}. Buat revision manifest baru; aset tidak ditimpa."
            )
        _upload_asset(upload_url, token, path)
    return release.get("html_url") or f"https://github.com/{repository}/releases/tag/{tag}"


def github_error_detail(exc):
    """Ambil pesan GitHub tanpa pernah mencetak header Authorization/token."""
    try:
        body = exc.read().decode("utf-8", errors="replace")
        data = json.loads(body)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return f"HTTP {exc.code}: {exc.reason}"
    message = data.get("message") or exc.reason
    errors = data.get("errors")
    if errors:
        return f"HTTP {exc.code}: {message} — {errors}"
    return f"HTTP {exc.code}: {message}"


def main():
    parser = argparse.ArgumentParser(description="Unggah manifest lisensi bertanda tangan ke GitHub Release.")
    parser.add_argument("--repository", required=True, help="Contoh: aditya-prasetyo/bayana-license-manifest")
    parser.add_argument("--manifest", required=True, help="File license-manifest.json hasil generator lokal")
    parser.add_argument("--signature", required=True, help="File license-manifest.sig hasil generator lokal")
    parser.add_argument("--tag", required=True, help="Contoh: manifest-r000001")
    parser.add_argument("--title", default="Manifest Lisensi BAYANA", help="Judul GitHub Release")
    args = parser.parse_args()

    for value in (args.manifest, args.signature):
        if not Path(value).is_file():
            raise SystemExit(f"File tidak ditemukan: {value}")
    try:
        from tools.github_release_cli import publish_manifest
        terms_assets = sorted(Path(args.manifest).parent.glob("terms-v*.txt")) + sorted(Path(args.manifest).parent.glob("terms-v*.pdf"))
        url = publish_manifest(args.repository, args.tag, args.title, args.manifest, args.signature, terms_assets)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"Publikasi manifest gagal: {exc}") from exc
    print("MANIFEST DIPUBLIKASIKAN:", url)


if __name__ == "__main__":
    main()
