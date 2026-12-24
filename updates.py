"""Consulta e instalación optativa de versiones publicadas en GitHub."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request

from version import VERSION

REPO = "TOMICC0/APPGESTION"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "Proyecto-App.exe"
USER_AGENT = "Proyecto-App-Updater"


def _request(url: str):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}), timeout=15)


def _version_tuple(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.removeprefix("v").split("."))


def check_for_update(instalada: str = VERSION, archivo: str = ASSET) -> dict | None:
    import json
    with _request(API) as response:
        release = json.load(response)
    version = release["tag_name"].removeprefix("v")
    if _version_tuple(version) <= _version_tuple(instalada):
        return None
    assets = {asset["name"]: asset for asset in release.get("assets", [])}
    if archivo not in assets or archivo + ".sha256" not in assets:
        return None
    return {"version": version, "exe_url": assets[archivo]["browser_download_url"],
            "hash_url": assets[archivo + ".sha256"]["browser_download_url"]}


def _download(url: str, destination: Path) -> None:
    with _request(url) as response, destination.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            output.write(chunk)


def install_update(release: dict) -> None:
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise RuntimeError("La instalación automática requiere el ejecutable de Windows.")
    current = Path(sys.executable).resolve()
    stage = Path(tempfile.mkdtemp(prefix="proyecto-app-update-"))
    downloaded = stage / ASSET
    checksum = stage / (ASSET + ".sha256")
    _download(release["exe_url"], downloaded)
    _download(release["hash_url"], checksum)
    expected = checksum.read_text(encoding="utf-8").strip().split()[0].lower()
    with downloaded.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if len(expected) != 64 or actual != expected:
        raise RuntimeError("La descarga no coincide con la firma SHA-256 publicada.")
    script = stage / "install.ps1"
    def quote(path: Path) -> str:
        return "'" + str(path).replace("'", "''") + "'"
    script.write_text(
        f"$pidToWait = {os.getpid()}\n"
        f"$source = {quote(downloaded)}\n"
        f"$target = {quote(current)}\n"
        "for ($i = 0; $i -lt 120; $i++) {\n"
        "  if (-not (Get-Process -Id $pidToWait -ErrorAction SilentlyContinue)) { break }\n"
        "  Start-Sleep -Milliseconds 500\n"
        "}\n"
        "Copy-Item -LiteralPath $source -Destination $target -Force -ErrorAction Stop\n"
        "Start-Process -FilePath $target -WindowStyle Normal\n",
        encoding="utf-8",
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                      "-WindowStyle", "Hidden", "-File", str(script)],
                     creationflags=creationflags, close_fds=True)
