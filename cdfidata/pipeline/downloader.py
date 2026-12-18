"""
Download and cache CDFI Fund public datasets locally.
Files are cached to avoid repeated downloads.
"""
import hashlib
import os
import zipfile
import requests
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError

from cdfidata.utils.schema import CACHE_DIR, TLR_URLS, TLR_FILE_SHA256, TLR_FILE_BYTES

try:
    _VERSION = version("cdfidata")
except PackageNotFoundError:
    _VERSION = "0.0.0"

DEFAULT_HEADERS = {
    "User-Agent": f"cdfidata/{_VERSION} (+https://github.com/Jaypatel1511/cdfi-data)",
    "Accept": "application/zip, application/octet-stream, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


def get_cache_dir() -> Path:
    """Return and create the local cache directory."""
    path = Path(CACHE_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_path(filename: str) -> Path:
    """Return the full cache path for a given filename."""
    return get_cache_dir() / filename


def is_cached(filename: str) -> bool:
    """Check if a file is already cached locally."""
    return cache_path(filename).exists()


def download_file(url: str, filename: str, force: bool = False) -> Path:
    """
    Download a file from a URL and cache it locally.

    Args:
        url:      Full URL to download from
        filename: Local filename to save as
        force:    Re-download even if cached

    Returns:
        Path to the cached file
    """
    path = cache_path(filename)

    if path.exists() and not force:
        print(f"Using cached file: {path}")
        return path

    print(f"Downloading {filename}...")
    print(f"URL: {url}")

    response = requests.get(url, stream=True, timeout=120, headers=DEFAULT_HEADERS)
    response.raise_for_status()

    total = int(response.headers.get("content-length", 0))
    downloaded = 0

    with open(path, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)
            downloaded += len(chunk)
            if total:
                pct = downloaded / total * 100
                print(f"\r  {pct:.1f}% ({downloaded/1e6:.1f}MB)", end="")

    print(f"\nSaved to {path}")
    return path


def extract_zip(zip_path: Path, extract_to: Path = None) -> list:
    """
    Extract a zip file to the cache directory.

    Args:
        zip_path:   Path to the zip file
        extract_to: Directory to extract to (default: cache dir)

    Returns:
        List of extracted file paths
    """
    extract_to = extract_to or get_cache_dir()

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        zf.extractall(extract_to)
        print(f"Extracted {len(names)} files to {extract_to}")

    return [extract_to / name for name in names]


ISSUES_URL = "https://github.com/Jaypatel1511/cdfi-data/issues"


class TLRFileMismatchError(ValueError):
    """The TLR zip for a pinned year is not the file cdfidata was validated against."""


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_tlr_file(year: int, path: Path) -> None:
    """Raise TLRFileMismatchError if ``path`` is not the pinned FY``year`` release.

    Years without a pin in TLR_FILE_SHA256 are not checked.
    """
    expected = TLR_FILE_SHA256.get(year)
    if expected is None:
        return
    got = _sha256(path)
    if got != expected:
        size = Path(path).stat().st_size
        raise TLRFileMismatchError(
            f"FY{year} TLR file {path} is not the release cdfidata was validated "
            f"against, so cdfidata will not load it (there is no override).\n"
            f"  expected SHA-256: {expected} ({TLR_FILE_BYTES.get(year, 0):,} bytes)\n"
            f"  actual SHA-256:   {got} ({size:,} bytes)\n"
            f"What you can do: if the download may have been interrupted, retry "
            f"with force=True. If it still differs, report it at {ISSUES_URL} "
            f"with both digests above. FY{year} is a closed historical release with "
            f"published counts, so different bytes mean the CDFI Fund changed it: "
            f"that is a new data release, to be re-validated in a new cdfidata "
            f"version before it is loaded."
        )


def download_tlr(year: int, force: bool = False, url: str = None) -> Path:
    """
    Download TLR/CLR zip file for a given fiscal year.

    Args:
        year:  Fiscal year e.g. 2022
        force: Re-download even if cached
        url:   Optional explicit URL. If provided, it is used directly and the
               TLR_URLS lookup is skipped. If None, falls back to TLR_URLS[year].

    Returns:
        Path to the downloaded zip file

    Raises:
        TLRFileMismatchError: the file's SHA-256 differs from TLR_FILE_SHA256[year].
    """
    if url is None:
        if year not in TLR_URLS:
            available = list(TLR_URLS.keys())
            raise ValueError(
                f"No TLR URL available for FY{year}. "
                f"Available years: {available}"
            )
        url = TLR_URLS[year]

    filename = f"TLR_CLR_FY{year}.zip"
    path = download_file(url, filename, force=force)
    # Checked on every call, cached or fresh, and for an explicit url= too:
    # the pin is on the FY{year} file, not on where it came from.
    verify_tlr_file(year, path)
    return path


def list_cached() -> list:
    """List all files currently in the local cache."""
    cache = get_cache_dir()
    files = list(cache.iterdir())
    if not files:
        print("Cache is empty.")
    else:
        print(f"Cached files in {cache}:")
        for f in sorted(files):
            size_mb = f.stat().st_size / 1e6
            print(f"  {f.name} ({size_mb:.1f}MB)")
    return files


def clear_cache() -> None:
    """Delete all cached files."""
    cache = get_cache_dir()
    count = 0
    for f in cache.iterdir():
        f.unlink()
        count += 1
    print(f"Cleared {count} cached files from {cache}")
