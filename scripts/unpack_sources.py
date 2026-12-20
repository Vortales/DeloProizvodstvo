#!/usr/bin/env python3
"""Safely expand the numbered source ZIPs into source_data/unpacked/.

This keeps the supplied archives unchanged. The extracted corpus and its manifest
are intentionally ignored by Git because they duplicate roughly 270 MB of input.
"""
from __future__ import annotations

import csv
import hashlib
import os
import stat
import sys
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES_DIR = ROOT / "source_data" / "archives"
ARCHIVE_GLOB = "Работа по обращениям_part_*.zip"
DESTINATION = ROOT / "source_data" / "unpacked"
MANIFEST = ROOT / "source_data" / "manifest.csv"


def safe_member_path(name: str) -> Path:
    """Return a safe relative path or fail closed."""
    if "\\" in name:
        raise ValueError(f"Backslash in archive member path: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError(f"Unsafe archive member path: {name!r}")
    if path.parts[0].endswith(":"):
        raise ValueError(f"Drive-qualified archive member path: {name!r}")
    return Path(*path.parts)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    archives = sorted(ARCHIVES_DIR.glob(ARCHIVE_GLOB))
    if not archives:
        print(f"No archives matching {ARCHIVE_GLOB!r} found in {ARCHIVES_DIR}", file=sys.stderr)
        return 2

    DESTINATION.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str | int]] = []
    extracted = skipped = total_bytes = 0

    for archive in archives:
        try:
            with ZipFile(archive) as bundle:
                bad = bundle.testzip()
                if bad is not None:
                    raise BadZipFile(f"CRC check failed for {bad!r}")
                for info in bundle.infolist():
                    relative = safe_member_path(info.filename)
                    if info.is_dir():
                        (DESTINATION / relative).mkdir(parents=True, exist_ok=True)
                        continue
                    mode = (info.external_attr >> 16) & 0o170000
                    if mode == stat.S_IFLNK:
                        raise ValueError(f"Symlink member is not allowed: {info.filename!r}")

                    destination = DESTINATION / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    if destination.exists():
                        archive_digest = hashlib.sha256()
                        with bundle.open(info) as source:
                            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                                archive_digest.update(chunk)
                        existing_digest = sha256_file(destination) if destination.is_file() else ""
                        if (
                            destination.is_file()
                            and destination.stat().st_size == info.file_size
                            and existing_digest == archive_digest.hexdigest()
                        ):
                            rows.append({
                                "archive": archive.name,
                                "member": info.filename,
                                "size_bytes": info.file_size,
                                "sha256": existing_digest,
                            })
                            skipped += 1
                            total_bytes += info.file_size
                            continue
                        raise FileExistsError(
                            f"Refusing to overwrite a different existing file: {destination}"
                        )

                    digest = hashlib.sha256()
                    written = 0
                    fd, temp_name = tempfile.mkstemp(
                        prefix=destination.name + ".", suffix=".part", dir=destination.parent
                    )
                    try:
                        with os.fdopen(fd, "wb") as output, bundle.open(info) as source:
                            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                                output.write(chunk)
                                digest.update(chunk)
                                written += len(chunk)
                        if written != info.file_size:
                            raise IOError(
                                f"Size mismatch for {info.filename!r}: {written} != {info.file_size}"
                            )
                        os.replace(temp_name, destination)
                    except Exception:
                        try:
                            os.unlink(temp_name)
                        except FileNotFoundError:
                            pass
                        raise

                    rows.append({
                        "archive": archive.name,
                        "member": info.filename,
                        "size_bytes": written,
                        "sha256": digest.hexdigest(),
                    })
                    extracted += 1
                    total_bytes += written
        except (BadZipFile, OSError, ValueError) as exc:
            print(f"ERROR {archive.name}: {exc}", file=sys.stderr)
            return 1

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("archive", "member", "size_bytes", "sha256"))
        writer.writeheader()
        writer.writerows(rows)

    print(f"Archives verified: {len(archives)}")
    print(f"Files extracted: {extracted}; already present: {skipped}")
    print(f"Expanded bytes: {total_bytes:,}")
    print(f"Local extraction: {DESTINATION.relative_to(ROOT)}")
    print(f"Local manifest: {MANIFEST.relative_to(ROOT)}")
    print("The extracted data and manifest are excluded from Git by .gitignore.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
