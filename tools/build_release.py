#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build installable legacy/Extension ZIPs and the GitHub source archive.

Run with Python 3.7 or newer. Blender and third-party packages are not needed
for packaging. Use Blender's Extension validator and the supplied runtime
tests separately before publishing a release.
"""

import argparse
import ast
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import time
import tokenize
import zipfile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODULE = "padeel_weldforge"
PRODUCT = "PadeeL-WeldForge"
ROOT_DOCUMENTS = ("README.md", "CREDITS.md", "LICENSE", "CHANGELOG.md")
INSTALLER_DOCUMENTS = (
    "docs/COMPATIBILITY_ID.md", "docs/validation_results.json", "docs/MODEL_BARU_ID.md", "docs/TITANIUM_DAN_NAVIGASI_ID.md",
    "docs/HEAT_ZONE_ID.md", "docs/PATH_DENSITY_STITCH_ID.md",
    "docs/PRESETS_BATCH_PREVIEW_ID.md", "docs/GAME_BAKE_ID.md",
    "assets/new_styles_v1.1.0.png", "assets/titanium_v1.2.0.png", "assets/heat_zone_v1.3.0.png",
)
SOURCE_ROOT_FILES = ROOT_DOCUMENTS + (
    ".gitignore", "blender_manifest.toml", "NOTICE", "NOTICE.md",
    "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SECURITY.md",
)
SOURCE_DIRECTORIES = (MODULE, "docs", "tests", "tools", "assets", ".github")
EXCLUDED_DIRECTORIES = {
    "__pycache__", ".git", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".venv", "venv", "vendor", "dist", "deliverables", "output", "outputs",
    "logs", "install_test", "install-tests", "install-temp", "test-results",
    "test_outputs", "incoming", "input", "input_compat",
}
EXCLUDED_SUFFIXES = {
    ".pyc", ".pyo", ".log", ".zip", ".tar", ".gz", ".xz", ".bz2",
    ".blend1", ".blend2", ".bak", ".tmp",
}
DEFAULT_ZIP_DATE = (2026, 12, 29, 0, 0, 0)


def _allowed_file(path, root):
    relative = path.relative_to(root)
    if any(part in EXCLUDED_DIRECTORIES for part in relative.parts):
        return False
    if path.is_symlink():
        raise ValueError("Release inputs must not be symbolic links: {}".format(relative))
    return path.is_file() and path.suffix.lower() not in EXCLUDED_SUFFIXES


def _collect_tree(directory, relative_to):
    if not directory.is_dir():
        return {}
    result = {}
    for path in sorted(directory.rglob("*")):
        if _allowed_file(path, relative_to):
            result[path.relative_to(relative_to).as_posix()] = path.read_bytes()
    return result


def _addon_metadata(source):
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "bl_info" for target in node.targets):
            value = ast.literal_eval(node.value)
            if isinstance(value, dict):
                return value, node
    raise ValueError("The legacy __init__.py must declare a literal bl_info dictionary")


def _statement_end(source, node):
    """Find an assignment's end on Python 3.7, before AST end_lineno existed."""
    end = getattr(node, "end_lineno", None)
    if end is not None:
        return end
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.start[0] >= node.lineno and token.type == tokenize.NEWLINE:
            return token.end[0]
    raise ValueError("Cannot locate the end of the legacy metadata declaration")


def _extension_init(source):
    _metadata, node = _addon_metadata(source)
    lines = source.splitlines(keepends=True)
    end = _statement_end(source, node)
    result = "".join(lines[:node.lineno - 1])
    result += "# Extension metadata is declared in blender_manifest.toml.\n"
    result += "".join(lines[end:])
    compile(result, "extension/__init__.py", "exec")
    return result.encode("utf-8")


def _manifest_value(text, name):
    # Only read our scalar metadata fields. Full TOML/schema validation is
    # performed by Blender's own extension validator, not reimplemented here.
    match = re.search(r'^\s*' + re.escape(name) + r'\s*=\s*"([^"\r\n]*)"\s*(?:#.*)?$', text, re.MULTILINE)
    if match is None:
        raise ValueError("Manifest is missing the string field: " + name)
    return match.group(1)


def _zip_date():
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch is None:
        return DEFAULT_ZIP_DATE
    timestamp = int(epoch)
    value = time.gmtime(timestamp)[:6]
    if not 1980 <= value[0] <= 2107:
        raise ValueError("SOURCE_DATE_EPOCH is outside the ZIP timestamp range")
    return value


def _write_zip(path, records):
    if not records:
        raise ValueError("Refusing to write an empty archive")
    timestamp = _zip_date()
    with zipfile.ZipFile(str(path), "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, payload in sorted(records.items()):
            relative = PurePosixPath(name)
            if relative.is_absolute() or ".." in relative.parts or "\\" in name:
                raise ValueError("Unsafe release path: " + name)
            info = zipfile.ZipInfo(name, timestamp)
            info.create_system = 3
            info.external_attr = (0o100644 << 16)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, payload, compresslevel=9)
    with zipfile.ZipFile(str(path)) as archive:
        broken = archive.testzip()
        if broken is not None:
            raise ValueError("Archive integrity check failed: " + broken)
        if set(archive.namelist()) != set(records):
            raise ValueError("Archive entries differ from the prepared file list")


def _source_records(root):
    result = {}
    for name in SOURCE_ROOT_FILES:
        path = root / name
        if path.is_file():
            result[name] = path.read_bytes()
    for directory in SOURCE_DIRECTORIES:
        result.update(_collect_tree(root / directory, root))
    # Repository-root documents are authoritative. The build injects them into
    # both install packages, avoiding stale duplicate copies in the source ZIP.
    for name in ROOT_DOCUMENTS:
        if name in result:
            result.pop(MODULE + "/" + name, None)
    return result


def _installer_readme(payload, version):
    """Adapt repository documentation to the installed package's layout."""
    text = payload.decode("utf-8")
    text = re.sub(r"(\]\()" + re.escape(MODULE) + r"/", r"\1", text)
    developer_section = (
        "## Untuk pengembang\n\n"
        "Paket ini berisi add-on siap instal. Untuk membaca struktur repository, "
        "menjalankan tes, atau membuat ZIP baru, gunakan `" + PRODUCT +
        "_GitHub_Source_v" + version + ".zip` dari halaman Releases.\n\n"
        "Paket source menyertakan folder `padeel_weldforge/`, `tests/`, `tools/`, "
        "dan panduan publikasi. Tidak ada dependensi Python pihak ketiga yang "
        "perlu dipasang oleh pengguna add-on.\n\n"
        "Riwayat perubahan tersedia di [CHANGELOG.md](CHANGELOG.md).\n\n"
    )
    text, count = re.subn(
        r"^## Untuk pengembang\n.*?(?=^## |\Z)",
        lambda _match: developer_section,
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    if count != 1:
        raise ValueError("README must have one 'Untuk pengembang' section for installer adaptation")
    return text.encode("utf-8")


def build_release(root, output_dir, only="all"):
    root, output_dir = Path(root).resolve(), Path(output_dir).resolve()
    package_dir = root / MODULE
    module_files = _collect_tree(package_dir, package_dir)
    if "__init__.py" not in module_files:
        raise ValueError("Source package not found: " + str(package_dir))
    for name in ROOT_DOCUMENTS:
        path = root / name
        if not path.is_file():
            raise ValueError("Required release document is missing: " + name)
        module_files[name] = path.read_bytes()

    source_init = module_files["__init__.py"].decode("utf-8")
    metadata, _node = _addon_metadata(source_init)
    version_tuple = metadata.get("version")
    if not isinstance(version_tuple, (tuple, list)) or len(version_tuple) != 3 or any(type(item) is not int or item < 0 for item in version_tuple):
        raise ValueError("bl_info version must be three non-negative integers")
    version = ".".join(str(item) for item in version_tuple)
    manifest = (root / "blender_manifest.toml").read_bytes()
    manifest_text = manifest.decode("utf-8")
    if _manifest_value(manifest_text, "id") != MODULE:
        raise ValueError("Extension id must match the package directory")
    if _manifest_value(manifest_text, "version") != version:
        raise ValueError("Extension and legacy versions do not match")
    if _manifest_value(manifest_text, "name") != metadata.get("name"):
        raise ValueError("Extension and legacy display names do not match")

    outputs = {}
    if only in ("legacy", "extension", "all"):
        module_files["README.md"] = _installer_readme(module_files["README.md"], version)
        for name in INSTALLER_DOCUMENTS:
            path = root / name
            if not path.is_file():
                raise ValueError("Required installer document is missing: " + name)
            module_files[name] = path.read_bytes()
    if only in ("legacy", "all"):
        outputs[PRODUCT + "_v" + version + ".zip"] = {
            MODULE + "/" + name: payload for name, payload in module_files.items()
            if name != "blender_manifest.toml"
        }
    if only in ("extension", "all"):
        extension = dict(module_files)
        extension["__init__.py"] = _extension_init(source_init)
        extension["blender_manifest.toml"] = manifest
        outputs[PRODUCT + "_v" + version + "_Extension.zip"] = extension
    if only in ("source", "all"):
        outputs[PRODUCT + "_GitHub_Source_v" + version + ".zip"] = _source_records(root)
    if not outputs:
        raise ValueError("Unknown package selection: " + only)

    output_dir.mkdir(parents=True, exist_ok=True)
    receipts = []
    with tempfile.TemporaryDirectory(prefix=".weldforge-build-", dir=str(output_dir)) as staging:
        staged = Path(staging)
        for name, records in outputs.items():
            temporary = staged / name
            _write_zip(temporary, records)
            receipts.append({
                "file": name,
                "bytes": temporary.stat().st_size,
                "sha256": hashlib.sha256(temporary.read_bytes()).hexdigest(),
                "entries": len(records),
            })
        for record in receipts:
            (staged / record["file"]).replace(output_dir / record["file"])
    return {"product": PRODUCT, "version": version, "packages": receipts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=PROJECT_ROOT, help="Repository root containing padeel_weldforge/")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "dist", help="Directory for generated ZIPs")
    parser.add_argument("--only", choices=("legacy", "extension", "source", "all"), default="all", help="Build one package type or all three")
    args = parser.parse_args(argv)
    result = build_release(args.source_dir, args.output_dir, args.only)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
