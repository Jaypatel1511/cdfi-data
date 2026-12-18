"""FY2022 file identity: load refuses a file that is not the validated release.

The FY2022 TLR moved (media/8016726/download -> 404 by 2026-12). The file at
the new path is byte-identical to the copy 0.4.0 was validated against, and its
SHA-256, size and members are recorded in schema.py. A URL can keep answering
200 while the file behind it changes, so load() checks the bytes, not the URL.
"""
import hashlib
import io
import zipfile

import pytest

from cdfidata.pipeline import downloader
from cdfidata.pipeline.downloader import TLRFileMismatchError
from cdfidata.sources.tlr import TLRLoader
from cdfidata.utils.schema import (
    TLR_FILE_BYTES, TLR_FILE_MEMBERS, TLR_FILE_SHA256, TLR_URLS,
)


def _zip_with_tlr_csv() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("tlr_fy22_release.csv", "ORIGINAL_LOAN_INVESTMENT_AMOUNT_\n100\n")
    return buf.getvalue()


@pytest.fixture
def fake_download(monkeypatch, tmp_path):
    """download_file returns a local zip instead of fetching; records calls."""
    content = _zip_with_tlr_csv()
    path = tmp_path / "TLR_CLR_FY2022.zip"
    path.write_bytes(content)
    calls = []

    def fake_download_file(url, filename, force=False):
        calls.append(url)
        return path

    monkeypatch.setattr(downloader, "download_file", fake_download_file)
    return path, content, calls


def test_fy2022_pin_is_recorded():
    assert TLR_URLS[2022] == (
        "https://www.cdfifund.gov/system/files/2024-12/FY2022_Data_Documentation_Instruction.zip"
    )
    assert TLR_FILE_SHA256[2022] == "abbdcc79c80d54a11ddd233a0fecb4a135d9be0213ca6e32e09fc55f0e5c2628"
    assert TLR_FILE_BYTES[2022] == 27_449_988
    assert "tlr_fy22_release.csv" in TLR_FILE_MEMBERS[2022]


def test_no_pinned_url_is_the_dead_media_link():
    assert not any("media/8016726" in u for u in TLR_URLS.values())


def test_load_refuses_a_different_fy2022_file(fake_download, tmp_path, monkeypatch):
    monkeypatch.setattr(downloader, "get_cache_dir", lambda: tmp_path)
    with pytest.raises(TLRFileMismatchError) as exc:
        TLRLoader().load(year=2022)
    msg = str(exc.value)
    assert "is not the release cdfidata was validated against" in msg
    import hashlib
    actual = hashlib.sha256((tmp_path / "TLR_CLR_FY2022.zip").read_bytes()).hexdigest()
    assert f"expected SHA-256: {TLR_FILE_SHA256[2022]}" in msg
    assert f"actual SHA-256:   {actual}" in msg
    assert "there is no override" in msg
    assert "retry with force=True" in msg
    assert "report it at https://github.com/Jaypatel1511/cdfi-data/issues" in msg
    assert "with both digests" in msg
    assert "new data release" in msg


def test_load_refuses_a_different_file_from_an_explicit_url(fake_download, tmp_path, monkeypatch):
    monkeypatch.setattr(downloader, "get_cache_dir", lambda: tmp_path)
    with pytest.raises(TLRFileMismatchError):
        TLRLoader().load(year=2022, url="https://example.com/other.zip")


def test_the_refusal_is_a_value_error_for_existing_handlers():
    assert issubclass(TLRFileMismatchError, ValueError)


def test_a_file_matching_the_pin_loads(fake_download, tmp_path, monkeypatch):
    path, content, _ = fake_download
    monkeypatch.setitem(TLR_FILE_SHA256, 2022, hashlib.sha256(content).hexdigest())
    monkeypatch.setattr(downloader, "get_cache_dir", lambda: tmp_path)
    df = TLRLoader().load(year=2022)
    assert len(df) == 1 and df["amount"].iloc[0] == 100


def test_unpinned_years_are_not_checked(tmp_path):
    p = tmp_path / "x.zip"
    p.write_bytes(b"anything")
    assert 2018 not in TLR_FILE_SHA256
    downloader.verify_tlr_file(2018, p)  # no raise


@pytest.mark.live
def test_fy2022_release_identity_live(tmp_path):
    """Live: the pinned FY2022 URL serves exactly the recorded file."""
    import requests
    r = requests.get(TLR_URLS[2022], headers=downloader.DEFAULT_HEADERS, timeout=180)
    r.raise_for_status()
    assert len(r.content) == TLR_FILE_BYTES[2022]
    assert hashlib.sha256(r.content).hexdigest() == TLR_FILE_SHA256[2022]
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert tuple(sorted(names)) == tuple(sorted(TLR_FILE_MEMBERS[2022]))
