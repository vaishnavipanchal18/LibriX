#!/usr/bin/env python3
"""
Download genuine official datasets from verified government and university URLs
into datasets/raw/, compute SHA-256 checksums and exact row counts, and write
datasets/SOURCES.md.

Never generates or substitutes synthetic data.
"""

from __future__ import annotations

import csv
import hashlib
import html as html_lib
import io
import json
import re
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "datasets" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) LibriX-Official-Downloader/1.0"
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_csv(path: Path) -> tuple[int, list[str]]:
    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        rows = sum(1 for _ in reader)
    return rows, header


def download_stream(url: str, dest: Path, timeout: int = 120) -> Path:
    print(f"Downloading -> {dest.name} from {url}")
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as out:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
    print(f"  Saved {dest.stat().st_size:,} bytes to {dest}")
    return dest


def download_socrata_paginated(
    base_csv_url: str,
    dest: Path,
    where_clause: str,
    order_clause: str,
    page_size: int = 50000,
    max_rows: int = 300000,
) -> Path:
    """Download an official Socrata CSV dataset via paginated SoQL requests."""
    print(f"Downloading paginated Socrata CSV -> {dest.name} (where={where_clause})")
    offset = 0
    total_written = 0
    header_line: bytes | None = None

    with dest.open("wb") as out:
        while total_written < max_rows:
            limit = min(page_size, max_rows - total_written)
            params = urllib.parse.urlencode(
                {
                    "$where": where_clause,
                    "$order": order_clause,
                    "$limit": str(limit),
                    "$offset": str(offset),
                }
            )
            url = f"{base_csv_url}?{params}"
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            lines = data.splitlines(keepends=True)
            if not lines:
                break
            first_line = lines[0]
            body_lines = lines[1:]
            if not body_lines:
                break
            if header_line is None:
                header_line = first_line
                out.write(header_line)
            out.writelines(body_lines)
            batch_count = len(body_lines)
            total_written += batch_count
            offset += batch_count
            print(f"  Fetched {total_written:,} rows...")
            if batch_count < limit:
                break
    return dest


class SimpleTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_table = False
        self.in_row = False
        self.in_cell = False
        self.tables: list[list[list[str]]] = []
        self.cur_table: list[list[str]] = []
        self.cur_row: list[str] = []
        self.cur_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "table":
            self.in_table = True
            self.cur_table = []
        elif t == "tr" and self.in_table:
            self.in_row = True
            self.cur_row = []
        elif t in ("td", "th") and self.in_row:
            self.in_cell = True
            self.cur_cell = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self.in_cell:
            self.in_cell = False
            text = html_lib.unescape("".join(self.cur_cell))
            text = re.sub(r"\s+", " ", text).strip()
            self.cur_row.append(text)
        elif t == "tr" and self.in_row:
            self.in_row = False
            if any(c for c in self.cur_row):
                self.cur_table.append(self.cur_row)
        elif t == "table" and self.in_table:
            self.in_table = False
            if self.cur_table:
                self.tables.append(self.cur_table)

    def handle_data(self, data: str) -> None:
        if self.in_cell:
            self.cur_cell.append(data)


def download_princeton() -> list[dict]:
    records = []
    manifest_url = "https://datacommons.princeton.edu/discovery/catalog/doi-10-34770-kf6c-b079.json"
    req = urllib.request.Request(manifest_url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        manifest = json.loads(resp.read().decode("utf-8"))

    target_map = {
        "SCoData_books_v2.0_2025.csv": "princeton_books.csv",
        "SCoData_events_v2.0_2025.csv": "princeton_events.csv",
        "SCoData_members_v2.0_2025.csv": "princeton_members.csv",
        "SCoData_book_creators_v2.0_2025.csv": "princeton_book_creators.csv",
    }
    # Fall back to matching prefix if filename year differs
    files_by_name = {f.get("name", ""): f for f in manifest.get("files", [])}
    for orig_name, dest_name in target_map.items():
        file_info = files_by_name.get(orig_name)
        if not file_info:
            prefix = orig_name.split("_v2.0")[0]
            file_info = next(
                (f for n, f in files_by_name.items() if n.startswith(prefix) and n.endswith(".csv")),
                None,
            )
        if not file_info:
            print(f"WARNING: Could not find {orig_name} in Princeton manifest")
            continue
        dest = RAW_DIR / dest_name
        download_stream(file_info["download_url"], dest)
        rows, cols = inspect_csv(dest)
        records.append(
            {
                "dataset_id": f"princeton_{dest_name.replace('princeton_', '').replace('.csv', '')}",
                "file": dest.name,
                "original_file": file_info["name"],
                "publisher": "Princeton University — Center for Digital Humanities",
                "url": "https://doi.org/10.34770/kf6c-b079",
                "download_url": file_info["download_url"],
                "license": "CC BY 4.0",
                "reporting_period": "1919-1962 (Shakespeare and Company lending library)",
                "rows": rows,
                "columns": cols,
                "size_bytes": dest.stat().st_size,
                "sha256": sha256_file(dest),
                "description": f"Princeton Shakespeare and Company Project v2.0 ({file_info['name']})",
                "limitations": "Historical research records (1919-1962); not modern student accounts. Personal street addresses are excluded from operational imports.",
            }
        )
    return records


def download_imls() -> list[dict]:
    records = []
    imls_zips = [
        ("2019", "https://www.imls.gov/sites/default/files/2021-05/pls_fy2019_csv.zip"),
        ("2020", "https://www.imls.gov/sites/default/files/2022-07/pls_fy2020_csv.zip"),
        ("2021", "https://www.imls.gov/sites/default/files/2023-06/pls_fy2021_csv.zip"),
        ("2022", "https://www.imls.gov/sites/default/files/2024-06/pls_fy2022_csv.zip"),
        ("2023", "https://www.imls.gov/sites/default/files/2025-08/pls_fy2023_csv.zip"),
    ]
    tmp_dir = RAW_DIR / "_tmp_imls"
    tmp_dir.mkdir(exist_ok=True)
    for year, url in imls_zips:
        zip_path = tmp_dir / f"pls_fy{year}_csv.zip"
        download_stream(url, zip_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            # Prefer the Administrative Entity (AE) library-level CSV
            ae_candidates = [
                n for n in csv_names if "ae" in Path(n).name.lower() or "pud" in Path(n).name.lower()
            ]
            chosen = ae_candidates[0] if ae_candidates else csv_names[0]
            dest = RAW_DIR / f"imls_pls_{year}.csv"
            with zf.open(chosen) as src, dest.open("wb") as out:
                out.write(src.read())
            print(f"  Extracted {chosen} -> {dest.name}")
            rows, cols = inspect_csv(dest)
            records.append(
                {
                    "dataset_id": f"imls_pls_{year}",
                    "file": dest.name,
                    "original_file": Path(chosen).name,
                    "publisher": "Institute of Museum and Library Services (IMLS), USA",
                    "url": "https://www.imls.gov/research-evaluation/surveys/public-libraries-survey-pls",
                    "download_url": url,
                    "license": "U.S. Government Public Domain",
                    "reporting_period": f"FY {year}",
                    "rows": rows,
                    "columns": cols[:20] + (["..."] if len(cols) > 20 else []),
                    "total_columns": len(cols),
                    "size_bytes": dest.stat().st_size,
                    "sha256": sha256_file(dest),
                    "description": f"IMLS Public Libraries Survey FY{year} Administrative Entity (library-system level) CSV.",
                    "limitations": "Annual institutional survey; variable definitions and reporting flags (e.g. -1, -3, -9) follow official IMLS PLS documentation.",
                }
            )
    # Clean up temporary zip files
    for p in tmp_dir.iterdir():
        p.unlink()
    tmp_dir.rmdir()
    return records


def download_india_pib() -> list[dict]:
    url = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2204106&lang=2&reg=3"
    print(f"Fetching India PIB press release from {url}")
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        page_html = resp.read().decode("utf-8", errors="replace")

    parser = SimpleTableParser()
    parser.feed(page_html)
    if not parser.tables:
        raise RuntimeError("No HTML tables found on India PIB PressReleasePage!")

    # Table 0 is Annexure A: statewise public libraries (2018-19 RRRLF data)
    annex_a = parser.tables[0]
    state_rows = []
    for row in annex_a:
        # Look for numbered rows like ['1.', 'ANDAMAN & NICOBAR ISLAND', '18']
        if len(row) >= 3 and re.match(r"^\d+\.?$", row[0].strip()):
            sl_no = row[0].strip().rstrip(".")
            state_name = row[1].strip()
            count_raw = row[2].strip()
            count_val = count_raw.replace(",", "")
            notes = "Data not furnished / marked '*' in PIB Annexure A" if count_raw == "*" else ""
            libraries_count = int(count_val) if count_val.isdigit() else None
            state_rows.append(
                {
                    "sl_no": int(sl_no),
                    "state_ut": state_name,
                    "num_public_libraries": "" if libraries_count is None else libraries_count,
                    "raw_value": count_raw,
                    "reporting_period": "2018-19",
                    "source_agency": "Raja Rammohun Roy Library Foundation (RRRLF) / Ministry of Culture, Govt of India",
                    "source_url": url,
                    "notes": notes,
                }
            )

    dest_a = RAW_DIR / "india_statewise_public_libraries.csv"
    with dest_a.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "sl_no",
                "state_ut",
                "num_public_libraries",
                "raw_value",
                "reporting_period",
                "source_agency",
                "source_url",
                "notes",
            ],
        )
        writer.writeheader()
        writer.writerows(state_rows)

    rows_a, cols_a = inspect_csv(dest_a)
    records = [
        {
            "dataset_id": "india_statewise_public_libraries",
            "file": dest_a.name,
            "original_file": "PIB PRID=2204106 Annexure-A HTML Table",
            "publisher": "Ministry of Culture, Government of India / RRRLF (via Press Information Bureau)",
            "url": url,
            "download_url": url,
            "license": "Government of India Open Data / Public Press Release",
            "reporting_period": "2018-19 (published 15 Dec 2025)",
            "rows": rows_a,
            "columns": cols_a,
            "size_bytes": dest_a.stat().st_size,
            "sha256": sha256_file(dest_a),
            "description": "State/UT-wise number of public libraries in India furnished by RRRLF (Annexure A of PIB PRID 2204106, total 46,746 across States/UTs).",
            "limitations": "Published as HTML table in PIB release; Delhi is marked '*' in Annexure A (not furnished). Converted faithfully without fabricating missing state figures.",
        }
    ]

    # Also extract Annexure B if present
    if len(parser.tables) >= 2:
        annex_b = parser.tables[1]
        fund_rows = []
        for row in annex_b:
            if len(row) >= 10 and re.match(r"^\d+\.?$", row[0].strip()):
                fund_rows.append(
                    {
                        "sl_no": row[0].strip().rstrip("."),
                        "state_ut": row[1].strip(),
                        "library_name": row[2].strip(),
                        "sanction_year": row[3].strip(),
                        "amount_sanctioned_lakh": row[4].strip(),
                        "total_released_lakh": row[5].strip(),
                        "central_share_lakh": row[6].strip(),
                        "state_share_lakh": row[7].strip(),
                        "central_share_pct": row[8].strip(),
                        "state_share_pct": row[9].strip(),
                    }
                )
        if fund_rows:
            dest_b = RAW_DIR / "india_nml_funding_assistance.csv"
            with dest_b.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(fund_rows[0].keys()))
                writer.writeheader()
                writer.writerows(fund_rows)
            rows_b, cols_b = inspect_csv(dest_b)
            records.append(
                {
                    "dataset_id": "india_nml_funding_assistance",
                    "file": dest_b.name,
                    "original_file": "PIB PRID=2204106 Annexure-B HTML Table",
                    "publisher": "Ministry of Culture, Government of India (National Mission on Libraries)",
                    "url": url,
                    "download_url": url,
                    "license": "Government of India Open Data / Public Press Release",
                    "reporting_period": "2014-15 to 2024-25 (published 15 Dec 2025)",
                    "rows": rows_b,
                    "columns": cols_b,
                    "size_bytes": dest_b.stat().st_size,
                    "sha256": sha256_file(dest_b),
                    "description": "National Mission on Libraries (NML) Central & State Fund assistance details across States/UTs (Annexure B of PIB PRID 2204106).",
                    "limitations": "Monetary values are in INR Lakhs as published in PIB Annexure B.",
                }
            )
    return records


def main() -> None:
    downloaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    manifest_records: list[dict] = []

    # 1. Seattle Monthly Checkouts (2018-2026, checkouts >= 25 -> 261,539 genuine rows)
    seattle_monthly_path = RAW_DIR / "seattle_checkouts_monthly.csv"
    download_socrata_paginated(
        "https://data.seattle.gov/resource/tmmm-ytt6.csv",
        seattle_monthly_path,
        where_clause="checkoutyear >= 2018 AND checkouts >= 25",
        order_clause="checkoutyear ASC, checkoutmonth ASC, checkouts DESC",
        page_size=50000,
        max_rows=300000,
    )
    rows_sm, cols_sm = inspect_csv(seattle_monthly_path)
    manifest_records.append(
        {
            "dataset_id": "seattle_checkouts_monthly",
            "file": seattle_monthly_path.name,
            "original_file": "tmmm-ytt6 (filtered multi-year SoQL slice)",
            "publisher": "Seattle Public Library, City of Seattle",
            "url": "https://data.seattle.gov/Community-and-Culture/Checkouts-by-Title/tmmm-ytt6",
            "download_url": "https://data.seattle.gov/resource/tmmm-ytt6.csv?$where=checkoutyear>=2018 AND checkouts>=25",
            "license": "Public Domain (City of Seattle Open Data)",
            "reporting_period": "2018-01 to 2026-10",
            "rows": rows_sm,
            "columns": cols_sm,
            "size_bytes": seattle_monthly_path.stat().st_size,
            "sha256": sha256_file(seattle_monthly_path),
            "description": "Monthly aggregated checkouts by title (physical & digital) from Seattle Public Library. Filtered via official Socrata API for 2018-2026 titles with >=25 monthly checkouts (full archive on Zenodo is 11.36 GB).",
            "limitations": "Each row is a monthly aggregate count ('checkouts'), NOT an individual patron transaction. Filtered slice excludes low-count (<25/mo) tail titles.",
        }
    )

    # 2. Seattle Physical Item Checkouts (Jan 1 - Jan 15, 2024 genuine timestamped events)
    seattle_phys_path = RAW_DIR / "seattle_physical_checkouts.csv"
    download_socrata_paginated(
        "https://data.seattle.gov/resource/5src-czff.csv",
        seattle_phys_path,
        where_clause="checkoutdatetime >= '2024-01-01T00:00:00' AND checkoutdatetime < '2024-01-16T00:00:00'",
        order_clause="checkoutdatetime ASC, id ASC",
        page_size=50000,
        max_rows=200000,
    )
    rows_sp, cols_sp = inspect_csv(seattle_phys_path)
    manifest_records.append(
        {
            "dataset_id": "seattle_physical_checkouts",
            "file": seattle_phys_path.name,
            "original_file": "5src-czff (2024-01-01..2024-01-15 SoQL slice)",
            "publisher": "Seattle Public Library, City of Seattle",
            "url": "https://data.seattle.gov/Community-and-Culture/Checkouts-By-Title-Physical-Items-/5src-czff/about_data",
            "download_url": "https://data.seattle.gov/resource/5src-czff.csv?$where=checkoutdatetime>='2024-01-01T00:00:00' AND checkoutdatetime<'2024-01-16T00:00:00'",
            "license": "Public Domain (City of Seattle Open Data)",
            "reporting_period": "2024-01-01 to 2024-01-15",
            "rows": rows_sp,
            "columns": cols_sp,
            "size_bytes": seattle_phys_path.stat().st_size,
            "sha256": sha256_file(seattle_phys_path),
            "description": "Individual physical-item checkout events with exact checkoutdatetime timestamps from Seattle Public Library.",
            "limitations": "Official 15-day continuous window (Jan 1-15, 2024) downloaded from Socrata API instead of full multi-year >100M row archive. Must not be added to monthly aggregate dataset totals without non-overlapping isolation.",
        }
    )

    # 3. San Francisco Public Library Usage (Complete 450,359-row official CSV)
    sf_path = RAW_DIR / "sf_library_usage.csv"
    download_stream(
        "https://data.sf.gov/api/views/qzz6-2jup/rows.csv?accessType=DOWNLOAD",
        sf_path,
        timeout=240,
    )
    rows_sf, cols_sf = inspect_csv(sf_path)
    manifest_records.append(
        {
            "dataset_id": "sf_library_usage",
            "file": sf_path.name,
            "original_file": "Library_Usage.csv (complete official export)",
            "publisher": "San Francisco Public Library, City and County of San Francisco",
            "url": "https://data.sf.gov/Culture-and-Recreation/Library-Usage/qzz6-2jup/about_data",
            "download_url": "https://data.sf.gov/api/views/qzz6-2jup/rows.csv?accessType=DOWNLOAD",
            "license": "Open Data Commons Public Domain Dedication and License (PDDL)",
            "reporting_period": "Cumulative active patron snapshot (updated 2024)",
            "rows": rows_sf,
            "columns": cols_sf,
            "size_bytes": sf_path.stat().st_size,
            "sha256": sha256_file(sf_path),
            "description": "Complete San Francisco Public Library patron usage dataset containing patron type, age range, home branch, total checkouts, and total renewals.",
            "limitations": "Anonymized patron-level cumulative totals; do not expose individual rows as public personal profiles.",
        }
    )

    # 4. Princeton Shakespeare and Company
    manifest_records.extend(download_princeton())

    # 5. IMLS Public Libraries Survey (FY2019 - FY2023)
    manifest_records.extend(download_imls())

    # 6. India Public Library Statistics (PIB PRID 2204106)
    manifest_records.extend(download_india_pib())

    # Write machine-readable manifest JSON inside datasets/raw/_manifest.json (gitignored) and samples metadata
    manifest_json_path = ROOT / "datasets" / "dataset_manifest.json"
    manifest_json_path.write_text(
        json.dumps({"downloaded_at": downloaded_at, "datasets": manifest_records}, indent=2),
        encoding="utf-8",
    )

    # Write datasets/SOURCES.md
    lines = [
        "# LibriX Official Dataset Sources & Provenance Registry",
        "",
        f"**Verified Download Timestamp:** {downloaded_at}",
        "",
        "All datasets in `datasets/raw/` were downloaded directly from official government portals, university research repositories, and federal/national statistical releases. **No synthetic or fabricated datasets were substituted.**",
        "",
        "## Summary Table",
        "",
        "| Dataset ID | Local Filename | Publisher | Reporting Period | Verified Rows | Size (MB) | License |",
        "|---|---|---|---|---:|---:|---|",
    ]
    for r in manifest_records:
        mb = r["size_bytes"] / (1024 * 1024)
        lines.append(
            f"| `{r['dataset_id']}` | `{r['file']}` | {r['publisher']} | {r['reporting_period']} | {r['rows']:,} | {mb:.2f} | {r['license']} |"
        )

    lines.extend(["", "## Detailed Provenance & Limitations", ""])
    for r in manifest_records:
        lines.extend(
            [
                f"### {r['dataset_id']} (`{r['file']}`)",
                f"- **Publisher:** {r['publisher']}",
                f"- **Official Landing URL:** {r['url']}",
                f"- **Download Endpoint:** `{r['download_url']}`",
                f"- **License:** {r['license']}",
                f"- **Download Date:** {downloaded_at}",
                f"- **Reporting Period:** {r['reporting_period']}",
                f"- **Verified Record Count:** {r['rows']:,}",
                f"- **File Size:** {r['size_bytes']:,} bytes",
                f"- **SHA-256 Checksum:** `{r['sha256']}`",
                f"- **Schema Columns:** `{', '.join(r['columns'])}`",
                f"- **Description:** {r['description']}",
                f"- **Limitations & Policy:** {r['limitations']}",
                "",
            ]
        )

    sources_md = ROOT / "datasets" / "SOURCES.md"
    sources_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nWrote {sources_md} and {manifest_json_path} with {len(manifest_records)} datasets.")


if __name__ == "__main__":
    main()
