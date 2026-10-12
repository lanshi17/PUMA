"""Resumable downloads with local SHA-256 receipts and bounded ZIP extraction."""

from __future__ import annotations

import fcntl
import hashlib
import json
import re
import stat
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import httpx

from .catalog import SOURCES, STATIC_DOWNLOADS

_receipt_lock = threading.Lock()


def utcnow() -> str:
    return datetime.now(UTC).isoformat()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def digest(path: Path, algorithm: str = "sha256") -> str:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _receipt(root: Path, key: str, value: dict) -> None:
    with _receipt_lock:
        root.mkdir(parents=True, exist_ok=True)
        with (root / "downloads.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            path = root / "downloads.json"
            values = json.loads(path.read_text()) if path.exists() else {}
            values[key] = value
            atomic_json(path, values)
            fcntl.flock(lock, fcntl.LOCK_UN)


def _parallel_transfer(url: str, partial: Path, size: int) -> None:
    """Fetch large archives in six bounded byte ranges, preserving a resumed prefix."""
    offset = partial.stat().st_size if partial.exists() else 0
    chunk_size = 32 * 1024**2
    chunks_dir = partial.with_suffix(".chunks")
    chunks_dir.mkdir(exist_ok=True)
    ranges = []
    start = offset
    while start < size:
        end = min(((start // chunk_size) + 1) * chunk_size, size) - 1
        ranges.append((start, end))
        start = end + 1

    def fetch_range(bounds: tuple[int, int]) -> Path:
        start, end = bounds
        path = chunks_dir / f"{start}-{end}.part"
        for attempt in range(4):
            present = path.stat().st_size if path.exists() else 0
            if present == end - start + 1:
                return path
            headers = {"Range": f"bytes={start + present}-{end}", "Accept-Encoding": "identity"}
            try:
                with (
                    httpx.Client(follow_redirects=True, timeout=httpx.Timeout(120, connect=30)) as client,
                    client.stream("GET", url, headers=headers) as response,
                ):
                    response.raise_for_status()
                    expected = f"bytes {start + present}-{end}/{size}"
                    if response.status_code != 206 or response.headers.get("content-range") != expected:
                        raise ValueError("Large-download server did not honor the requested byte range")
                    with path.open("ab") as stream:
                        for chunk in response.iter_bytes(1024 * 1024):
                            stream.write(chunk)
                if path.stat().st_size != end - start + 1:
                    raise ValueError("Incomplete large-download range")
                return path
            except (httpx.HTTPError, OSError, ValueError):
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
        raise RuntimeError("Range retries exhausted")

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(fetch_range, bounds) for bounds in ranges]
        for future in as_completed(futures):
            future.result()
    with partial.open("ab") as output:
        for start, end in ranges:
            path = chunks_dir / f"{start}-{end}.part"
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    output.write(chunk)
            output.flush()
            # This exact temporary range is now preserved in the resumable archive.
            path.unlink()


def download_file(
    root: Path, source: str, filename: str, url: str, size: int | None = None, checksum: str | None = None
) -> Path:
    """Never marks a response complete before length/checksum and format checks pass."""
    relative = Path("raw") / source / filename
    destination = (root / relative).resolve()
    if not destination.is_relative_to(root.resolve()):
        raise ValueError("Download path escapes data root")
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    key = relative.as_posix()
    receipt = {
        "source": source,
        "path": key,
        "url": url,
        "expected_bytes": size,
        "upstream_checksum": checksum,
    }
    if destination.exists():
        valid = size is None or destination.stat().st_size == size
        observed_sha256 = digest(destination)
        previous_file = root / "downloads.json"
        previous = json.loads(previous_file.read_text()).get(key, {}) if previous_file.exists() else {}
        if previous.get("url") and previous["url"] != url:
            valid = False
        if previous.get("sha256"):
            valid = valid and observed_sha256 == previous["sha256"]
        if checksum:
            algorithm, expected = checksum.split(":", 1)
            valid = valid and digest(destination, algorithm) == expected
        if valid:
            _receipt(
                root,
                key,
                {
                    **receipt,
                    "status": "complete",
                    "bytes": destination.stat().st_size,
                    "sha256": observed_sha256,
                    "verified_at": utcnow(),
                },
            )
            return destination
        destination.replace(destination.with_suffix(f".invalid-{time.time_ns()}"))
    error = None
    for attempt in range(4):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            headers = {"User-Agent": "PUMA-Research/0.1", "Accept-Encoding": "identity"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
            # Public URLs are sufficient. Never forward user API tokens to redirected hosts.
            if size is not None and offset == size:
                pass  # A completed .part file still needs its checksums and format verified.
            elif size is not None and size > 512 * 1024**2:
                _parallel_transfer(url, partial, size)
            else:
                with (
                    httpx.Client(follow_redirects=True, timeout=httpx.Timeout(120, connect=30)) as client,
                    client.stream("GET", url, headers=headers) as response,
                ):
                    response.raise_for_status()
                    append = offset > 0 and response.status_code == 206
                    if append and not response.headers.get("content-range", "").startswith(
                        f"bytes {offset}-"
                    ):
                        raise ValueError("Invalid Content-Range while resuming")
                    with partial.open("ab" if append else "wb") as stream:
                        for chunk in response.iter_bytes(1024 * 1024):
                            stream.write(chunk)
            if size is not None and partial.stat().st_size != size:
                raise ValueError(f"Size mismatch: expected {size}, received {partial.stat().st_size}")
            if checksum:
                algorithm, expected = checksum.split(":", 1)
                if digest(partial, algorithm) != expected:
                    # Preserve bad bytes for diagnosis, then retry from zero.
                    partial.replace(partial.with_suffix(f".invalid-{int(time.time())}"))
                    raise ValueError("Upstream checksum mismatch")
            if destination.suffix.lower() == ".zip" and not zipfile.is_zipfile(partial):
                partial.replace(partial.with_suffix(f".invalid-{int(time.time())}"))
                raise ValueError("Server did not return a ZIP archive")
            if destination.suffix.lower() in {".json", ".jsonl", ".csv"}:
                with partial.open("rb") as probe:
                    if probe.read(256).lstrip().lower().startswith((b"<!doctype html", b"<html")):
                        raise ValueError("HTML challenge page returned instead of dataset")
            partial.replace(destination)
            _receipt(
                root,
                key,
                {
                    **receipt,
                    "status": "complete",
                    "bytes": destination.stat().st_size,
                    "sha256": digest(destination),
                    "verified_at": utcnow(),
                },
            )
            print(f"Downloaded {source}/{filename}: {destination.stat().st_size:,} bytes", flush=True)
            return destination
        except (OSError, ValueError, httpx.HTTPError) as exc:
            error = f"{type(exc).__name__}: {str(exc).split('For more information')[0][:300]}"
            _receipt(
                root,
                key,
                {
                    **receipt,
                    "status": "incomplete",
                    "bytes": partial.stat().st_size if partial.exists() else 0,
                    "error": error,
                    "updated_at": utcnow(),
                },
            )
            time.sleep(min(2**attempt, 8))
    raise RuntimeError(f"{source}/{filename}: {error}")


def safe_extract(
    archive: Path, destination: Path, max_bytes: int = 12 * 1024**3, max_files: int = 100_000
) -> None:
    """Preflight every member; reject traversal, symlinks, devices and ZIP bombs."""
    destination = destination.resolve()
    with zipfile.ZipFile(archive) as zipped:
        entries = zipped.infolist()
        if len(entries) > max_files or sum(entry.file_size for entry in entries) > max_bytes:
            raise ValueError("ZIP exceeds configured extraction bounds")
        for entry in entries:
            name = entry.filename.replace("\\", "/")
            path = PurePosixPath(name)
            mode = entry.external_attr >> 16
            if path.is_absolute() or ".." in path.parts or re.match(r"^[A-Za-z]:", name):
                raise ValueError(f"Unsafe ZIP member: {name}")
            if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) and not (stat.S_ISREG(mode) or stat.S_ISDIR(mode))):
                raise ValueError("ZIP symlinks and special files are forbidden")
            target = (destination / name).resolve()
            if not target.is_relative_to(destination):
                raise ValueError("ZIP member escapes destination")
            if entry.compress_size and entry.file_size / entry.compress_size > 2000:
                raise ValueError("Suspicious ZIP compression ratio")
        destination.mkdir(parents=True, exist_ok=True)
        for entry in entries:
            target = destination / entry.filename.replace("\\", "/")
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.stat().st_size == entry.file_size:
                continue
            with zipped.open(entry) as source, target.open("wb") as output:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    output.write(chunk)


def download_sources(root: Path, selected: list[str], include_large: bool = False) -> list[str]:
    selected = selected or [
        source["id"] for source in SOURCES if include_large or source["id"] != "fetal_planes"
    ]
    jobs = [(source, *spec) for source in selected for spec in STATIC_DOWNLOADS[source]]
    errors = []
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(download_file, root, *job): job for job in jobs}
        for future in as_completed(futures):
            try:
                future.result()
            except (RuntimeError, OSError, ValueError, httpx.HTTPError) as exc:
                errors.append(str(exc))
                print(f"Incomplete: {exc}", flush=True)
    samples = root / "raw/slake/samples.json"
    if "slake" in selected and samples.exists():
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = []
            for sample in json.loads(samples.read_text())["samples"]:
                filename = sample["filepath"]
                url = f"https://huggingface.co/datasets/Voxel51/SLAKE/resolve/794df7cf2fe83d6ac43c78a591fda52bc67ec5e0/{filename}"
                futures.append(executor.submit(download_file, root, "slake", filename, url))
            for future in as_completed(futures):
                try:
                    future.result()
                except (RuntimeError, OSError, ValueError, httpx.HTTPError) as exc:
                    errors.append(str(exc))
    return errors


def source_status(root: Path) -> list[dict]:
    receipt_file = root / "downloads.json"
    receipts = json.loads(receipt_file.read_text()) if receipt_file.exists() else {}
    result = []
    for source in SOURCES:
        files = [item for item in receipts.values() if item["source"] == source["id"]]
        complete = [item for item in files if item["status"] == "complete"]
        partial_bytes = sum(
            path.stat().st_size for path in (root / "raw" / source["id"]).rglob("*.part") if path.is_file()
        )
        status = "not_downloaded"
        if complete:
            status = "partial" if len(complete) < len(files) else "downloaded_subset"
            if source["role"] == "source_catalog":
                status = "catalog_only"
        elif files:
            status = "incomplete"
        if partial_bytes:
            status = "partial" if complete else "incomplete"
        result.append(
            {
                **source,
                "status": status,
                "downloaded_bytes": sum(item["bytes"] for item in complete),
                "partial_bytes": partial_bytes,
            }
        )
    return result
