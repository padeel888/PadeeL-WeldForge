"""Fetch Linux Blender test runtimes from official release directories only.

Developer utility: run with host Python 3.12+ for safe tar extraction filters.
This script is not imported by the add-on or run inside Blender's old Python.
"""
import argparse
import hashlib
import json
import re
import subprocess
import tarfile
from pathlib import Path
from urllib.request import urlopen


BASE = "https://download.blender.org/release/"
ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor"


def read(url):
    with urlopen(url, timeout=60) as response:
        return response.read()


def fetch(version):
    series = ".".join(version.split(".")[:2]).rstrip("abcdefghijklmnopqrstuvwxyz")
    directory = BASE + "Blender" + series + "/"
    listing = read(directory).decode("utf-8")
    names = re.findall(r'href="([^"]+)"', listing)
    if version == series and series != "2.82":
        versions = set(re.findall(r"blender-(\d+\.\d+\.\d+)-linux-x64\.tar\.xz", listing))
        version = max(versions, key=lambda item: tuple(int(part) for part in item.split(".")))
    filename = "blender-{}-{}.tar.xz".format(version, "linux64" if series == "2.82" else "linux-x64")
    if filename not in names:
        raise ValueError("Official archive not listed: " + filename)
    checksum_name = "release{}.sha256".format(version.replace(".", "")) if series == "2.82" else "blender-{}.sha256".format(version)
    checksum_url = directory + checksum_name
    checksum_text = read(checksum_url).decode("ascii")
    checksum = None
    for line in checksum_text.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[-1].lstrip("*") == filename:
            checksum = fields[0]
            break
    if checksum is None:
        raise ValueError("Official SHA256 missing for " + filename)
    VENDOR.mkdir(parents=True, exist_ok=True)
    archive = VENDOR / filename
    if not archive.exists():
        part = archive.with_name(filename + ".part")
        print("DOWNLOAD", filename, flush=True)
        digest = hashlib.sha256()
        with urlopen(directory + filename, timeout=120) as response, part.open("wb") as target:
            while True:
                chunk = response.read(4 * 1024 * 1024)
                if not chunk:
                    break
                target.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != checksum:
            raise ValueError("SHA256 mismatch for " + filename)
        part.replace(archive)
    else:
        with archive.open("rb") as source:
            digest = hashlib.sha256()
            for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != checksum:
            raise ValueError("Existing archive SHA256 mismatch for " + filename)
    executable = VENDOR / filename[:-7] / "blender"
    if not executable.exists():
        print("EXTRACT", filename, flush=True)
        with tarfile.open(archive) as source:
            for member in source.getmembers():
                path = Path(member.name)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("Unsafe archive member " + member.name)
            source.extractall(VENDOR, filter="data")
    checked = subprocess.run([str(executable), "--version"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    record = {
        "requested_version": version,
        "archive_url": directory + filename,
        "checksum_url": checksum_url,
        "sha256": checksum,
        "size_bytes": archive.stat().st_size,
        "executable": str(executable),
        "version_command_returncode": checked.returncode,
        "version_output": checked.stdout.strip(),
    }
    receipt = VENDOR / ("blender-" + version + "-receipt.json")
    receipt.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2), flush=True)
    if checked.returncode:
        raise RuntimeError("Official runtime could not start: " + version)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    fetch(parser.parse_args().version)
