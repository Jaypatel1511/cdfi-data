# Changelog

## [0.4.1] — 2026-12-18

### Fixed
- **FY2022 TLR download (closes #3).** `TLR_URLS[2022]`,
  `media/8016726/download?inline` (pinned since 0.2.0), returns 404 by 2026-12;
  the weekly live-URL run opened #3 on 2026-11-24. Re-pinned to
  `/system/files/2024-12/FY2022_Data_Documentation_Instruction.zip`. **Same
  file, not a new release:** it is byte-identical (SHA-256 `abbdcc79…5c2628`,
  27,449,988 bytes) to the copy the 0.4.0 loader cached from the old URL on
  2026-06-24, so the row counts (1,002,505 for FY2022), headers and
  not-reported shares in `docs/CANONICAL_SCHEMA.md` still describe it.
  Without this fix, `load(year=2022)`, `load_range()` and `load_cumulative()`
  raise `HTTPError` on any machine without a cached copy.
- **`clean_strings` under pandas 3's `str` dtype.** It picked columns with
  `select_dtypes(include="object")`. On pandas 3, `read_csv(dtype=str)` gives
  `str` columns, which that call still includes only under a `Pandas4Warning`,
  and pandas 4 will drop them, silently skipping the whitespace strip. It now
  takes every object or `StringDtype` column, with no deprecated path (tests run
  with `future.infer_string` on and `Pandas4Warning` as an error).
- **`standardize` crashed on a bool column with a blank cell**, on every pandas
  version: `_parse_bool` leaves `True`/`False`/`None` in an object column and the
  strip then called `.str` on it (`AttributeError: Can only use .str accessor
  with string values`). `CLR_DTYPES` casts `low_income_area`, `minority_area`
  and `rural_area` to bool (CLR, not TLR: TLR has no bool columns). Non-string
  values are now left as they are.
- **A whitespace-only bool cell became `False`; it is now `None`.**
  `BOOL_FALSE_VALUES` contained `""`, so a cell of spaces, stripped, read as
  "no": a fabricated negative. `read_csv` already turns an empty cell into NaN,
  so only whitespace-only cells took that path. The blank is removed from the
  set; no value set or default in the cleaner holds another blank. This predates
  0.4.1 and is fixed here because this release changes that cleaner path. No
  shipped output changes: the bool columns are CLR's, and the real CLR file does
  not load (see Known issues).

### Added
- `TLR_FILE_SHA256`, `TLR_FILE_BYTES`, `TLR_FILE_MEMBERS` in `schema.py` record
  the FY2022 file's identity (the five members: the AMIS documentation PDF, the
  Feb 2022 TLR guidance PDF, `clr_fy22_release.csv`, the release readme PDF,
  `tlr_fy22_release.csv`). `download_tlr()`, and so every `load()`, raises
  `TLRFileMismatchError` (a `ValueError`) if the FY2022 zip, cached or fresh or
  from an explicit `url=`, has a different SHA-256. A URL that keeps answering
  200 can still serve a re-released file, and a different file is a data
  release that needs re-validating, not a silent load. FY2018–FY2021 are not
  pinned yet (their URLs answer 200 with the byte counts cached in June).
  The error names the expected and actual SHA-256, says to retry with
  `force=True` if the download may have been cut short, and otherwise to report
  it on the issue tracker with both digests.
- **The refusal has no override, by design.** FY2022 TLR is a closed historical
  release with published counts, so different bytes mean changed history;
  nmtc-mapper's LIC file is a live, re-issued list, so there a changed file warns.
- Live test `test_fy2022_release_identity_live`: the pinned URL serves exactly
  the recorded bytes and members.

### Known, not fixed here
- **The real FY2022 CLR file does not load**, under 0.4.0 or 0.4.1.
  `CLRLoader().load_from_file("clr_fy22_release.csv")` (387,484 rows, from the
  pinned FY2022 zip) raises `ValueError: Required column(s) ['total_amount'] not
  found after standardization; the source schema may have changed.` `CLR_COLUMNS`
  expects `FISCAL_YEAR, STATE, CENSUS_TRACT, …`; the file's headers are
  `org_id, trans_id, fiscal_year_del__c, fipscode_2010, purpose__c,
  originated_total_amount__c, originated_total_number__c, litp_amount__c,
  litp_number__c, otp_amount__c, otp_number__c, AwardCategory`. The first
  mismatch is the first header, `org_id`; none of the twelve maps. The file has
  no `low_income_area`/`minority_area`/`rural_area` columns at all. This is
  0.4.2, starting with a recon of the CLR schema.
- `ILR_URL` (data.gov) and `NMTC_URL` (cdfifund.gov) in `schema.py` both return
  404. No code path or test uses either.

## [0.4.0] — 2026-06-24

### Added
- FY2018 and FY2019 TLR coverage (ACPR schema, mapped via `ACPR_COLUMNS`). Both
  releases are the byte-identical 60-column ACPR header set — 0 columns unmapped —
  so they load through the existing map with no new schema work. `award_category`
  is the only canonical-absent field (AMIS-only), reindexed to NaN as with
  FY2020/FY2021. A live header-schema regression (`test_real_headers_map_live`)
  now locks FY2018/FY2019 headers == the ACPR set, catching any future
  CDFI Fund re-release that silently changes the schema.

### Changed
- `load_cumulative()` / `load_range()` now span FY2018–FY2022 (previously
  FY2020–FY2022) — additive coverage; downstream row counts increase. Each ACPR
  release carries prior-year late submissions (documented overlap; the FY2018
  release reports FY2017 + FY2018, FY2019 reports FY2018 + FY2019, etc.), so the
  same `fiscal_year` is restated across consecutive releases — `source_release`
  disambiguates. Overlap guidance in the loader docstrings and
  `docs/CANONICAL_SCHEMA.md` generalized from "FY2022 restates FY2021" to the
  whole ACPR series, with a per-release reconciliation table.

## [0.3.2] — 2026-06-24

### Fixed
- User-Agent for CDFI Fund downloads aligned to the portfolio identifying-token
  standard (cdfidata/<ver> (+repo) + Accept/Accept-Language), replacing a
  browser-mimic "Mozilla/5.0 (compatible; cdfidata…)" string. A browser UA over
  a python-requests TLS stack is a fingerprint mismatch that can 403 on
  RESIDENTIAL connections. NOT a cloud/403 fix — cdfifund.gov does not block
  datacenter IPs (one-time cached bulk download).

### Internal/CI
- ci.yml now runs pytest with -m "not live" so cloud runners no longer execute
  the live cdfifund.gov tests (false-red / fingerprint avoidance). release.yml's
  test-wheel job already deselected live; unchanged.

## [0.3.1] — 2026-06-04

### Fixed
- TLRLoader.summary() printed "FYNone" for a single-year load_range(Y, Y); the
  single-release header now falls back to the loaded source_release label (e.g. "FY2020").

### Internal/CI
- ci.yml actions SHA-pinned (checkout v4.3.1, setup-python v5.6.0) to match
  release.yml; test_schema_doc_matches_canonical strengthened to verify the full
  header->canonical mapping against schema.py.

## [0.3.0] — 2026-06-03

### Added
- load_cumulative() and load_range(start, end): cumulative TLR for the AMIS era (FY2020–FY2022),
  stacked with provenance, NO dedup.
- source_release and state provenance columns on all loads (output now 63 cols: 61 canonical + 2).
- docs/CANONICAL_SCHEMA.md.

### Changed — single-year load() output (affects existing load(year=...))
- Unified 61-column canonical schema across both export eras.
- naics_name → naics_code (renamed; holds 6-digit NAICS codes, not names).
- capacity_* (×5) now numeric (float).
- ACPR FY2020/FY2021 FIPS leading-zero recovery: fips_code zero-padded to 11; derived state corrected.
- Documented not-reported codes nulled to NaN, field-specifically: interest_rate 99, term_months 999,
  points 99, naics_code 999999. (points 100 left as-is — see docs/CANONICAL_SCHEMA.md.)
- summary() is now multi-release-aware (per-source_release breakdown + overlap caveat instead of a
  misleading cross-release total).

### Notes
- Releases overlap on fiscal_year — FY2022 (AMIS) restates/expands prior-year (FY2021) data;
  fiscal_year is NOT a dedup key across releases.
- Field completeness is era-dependent (rate/term/NAICS especially). Prefer filtering by source_release;
  do not naively aggregate the full cumulative frame.
- fiscal_year is the CDFI Fund "TLR Submission Year" (name kept, caveat documented).

## 0.2.0 — 2026-06-01

- Added: browser User-Agent on downloads (defensive against CDN configs that reject default agents).
- Fixed: FY2022 TLR URL refreshed to the current CDFI Fund media URL; removed dead FY2021 URL.
- Fixed: TLR column schema replaced with the real AMIS Salesforce headers — load(year=2022)
  now returns real data (previously raised KeyError: 'amount' on every real load).
- Added: optional url= override on load()/download_tlr(); latin-1 fallback for non-UTF-8 files.
- Added: 'state' column derived from fips_code; filter_state and summary now work on real data.
- Changed: filter_loan_type now matches transaction_type; drop_empty_rows raises a clear
  ValueError on missing required columns instead of a bare KeyError.
- Note: load_sample is still illustrative; schema reconciliation deferred to 0.2.1.

## 0.1.8

- Docs: removed phantom LCA (H-1B/OFLC) dataset claim and trimmed package description to implemented datasets (TLR, CLR, Awards). Fixed `__version__` drift (was 0.1.0). No code/behavior changes.
