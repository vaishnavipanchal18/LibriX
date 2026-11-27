"""Dedicated official dataset adapters preserving institution & granularity boundaries."""

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import pandas as pd
from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.app.models.analytics import (
    BranchMetric,
    InstitutionalStatistic,
    PatronUsageMetric,
)
from streaming.schemas.event_schema import LibraryEvent, deterministic_event_id


def _clean_str(val: object, default: str = "") -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    s = str(val).strip()
    return s if s and s.lower() != "nan" else default


def _safe_int(val: object, default: int = 0) -> int:
    try:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return default
        return int(float(str(val).replace(",", "").strip()))
    except (ValueError, TypeError):
        return default


def iter_seattle_monthly_events(
    csv_path: Path,
    chunk_size: int = 5000,
    row_limit: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> Iterator[tuple[int, LibraryEvent]]:
    """Yield AGGREGATED_CHECKOUT events from seattle_checkouts_monthly.csv without loading whole file."""
    row_idx = 0
    yielded = 0
    for chunk in pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False):
        for rec in chunk.to_dict(orient="records"):
            row_idx += 1
            year = _safe_int(rec.get("checkoutyear"), 0)
            month = _safe_int(rec.get("checkoutmonth"), 0)
            checkouts = _safe_int(rec.get("checkouts"), 0)
            if year < 2005 or not (1 <= month <= 12) or checkouts <= 0:
                continue

            ym = f"{year:04d}-{month:02d}"
            if date_from and ym < date_from[:7]:
                continue
            if date_to and ym > date_to[:7]:
                continue

            title = _clean_str(rec.get("title"), "Untitled")[:500]
            creator = _clean_str(rec.get("creator"))[:255] or None
            subjects = _clean_str(rec.get("subjects"), "General")
            category = subjects.split(",")[0].strip()[:255] or "General"
            mat_type = _clean_str(rec.get("materialtype"), "BOOK").upper()[:64]
            isbn = _clean_str(rec.get("isbn")).split(",")[0].strip()[:64]
            book_key = isbn or re.sub(r"[^a-zA-Z0-9]+", "-", title[:80]).strip("-").lower() or f"spl-{row_idx}"

            evt = LibraryEvent(
                event_id=deterministic_event_id("spl_monthly", year, month, mat_type, title[:80], checkouts),
                event_type="AGGREGATED_CHECKOUT",
                event_time=datetime(year, month, 1, 0, 0, tzinfo=timezone.utc),
                library_id="SPL-SEA",
                book_id=book_key[:128],
                title=title,
                author=creator,
                category=category,
                material_type=mat_type,
                quantity=checkouts,
                source="HISTORICAL",
                dataset_id="seattle_checkouts_monthly",
                metadata={"usageclass": _clean_str(rec.get("usageclass")), "checkouttype": _clean_str(rec.get("checkouttype"))},
            )
            yield row_idx, evt
            yielded += 1
            if row_limit and yielded >= row_limit:
                return


def iter_seattle_physical_events(
    csv_path: Path,
    chunk_size: int = 5000,
    row_limit: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> Iterator[tuple[int, LibraryEvent]]:
    """Yield timestamped HISTORICAL_CHECKOUT events from seattle_physical_checkouts.csv."""
    row_idx = 0
    yielded = 0
    for chunk in pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False):
        for rec in chunk.to_dict(orient="records"):
            row_idx += 1
            dt_str = _clean_str(rec.get("checkoutdatetime"))
            if not dt_str:
                continue
            try:
                evt_time = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                if evt_time.tzinfo is None:
                    evt_time = evt_time.replace(tzinfo=timezone.utc)
            except ValueError:
                continue

            date_str = evt_time.strftime("%Y-%m-%d")
            if date_from and date_str < date_from[:10]:
                continue
            if date_to and date_str > date_to[:10]:
                continue

            raw_id = _clean_str(rec.get("id"), str(row_idx))
            title = _clean_str(rec.get("itemtitle"), "Untitled Physical Item")[:500]
            subjects = _clean_str(rec.get("subjects"), "General")
            category = subjects.split(",")[0].strip()[:255] or "General"
            bib = _clean_str(rec.get("bibnumber"), raw_id)

            evt = LibraryEvent(
                event_id=deterministic_event_id("spl_phys", raw_id),
                event_type="HISTORICAL_CHECKOUT",
                event_time=evt_time,
                library_id="SPL-PHYS",
                book_id=f"BIB-{bib}"[:128],
                title=title,
                category=category,
                material_type=_clean_str(rec.get("itemtype"), "PHYSICAL").upper()[:64],
                quantity=1,
                source="HISTORICAL",
                dataset_id="seattle_physical_checkouts",
                metadata={"collection": _clean_str(rec.get("collection")), "callnumber": _clean_str(rec.get("callnumber"))},
            )
            yield row_idx, evt
            yielded += 1
            if row_limit and yielded >= row_limit:
                return


def iter_princeton_events(
    csv_path: Path,
    chunk_size: int = 5000,
    row_limit: int | None = None,
) -> Iterator[tuple[int, LibraryEvent]]:
    """Yield historical lending events from Princeton Shakespeare & Company (1919-1962)."""
    row_idx = 0
    yielded = 0
    for chunk in pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False):
        for rec in chunk.to_dict(orient="records"):
            row_idx += 1
            ev_type_raw = _clean_str(rec.get("event_type"), "").lower()
            if "borrow" not in ev_type_raw:
                continue
            start_str = _clean_str(rec.get("start_date"))
            if not start_str:
                continue
            m = re.match(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", start_str)
            if not m:
                continue
            y = int(m.group(1))
            mo = int(m.group(2) or 1)
            d = int(m.group(3) or 1)
            try:
                evt_time = datetime(y, min(max(mo, 1), 12), min(max(d, 1), 28), tzinfo=timezone.utc)
            except ValueError:
                continue

            title = _clean_str(rec.get("item_title"), "Shakespeare & Co. Volume")[:500]
            author = _clean_str(rec.get("item_authors"))[:255] or None
            member_id = _clean_str(rec.get("member_ids"), "historical-member")[:128]
            item_uri = _clean_str(rec.get("item_uri"), f"sco-{row_idx}")[:128]

            evt = LibraryEvent(
                event_id=deterministic_event_id("princeton_sco", row_idx, start_str, item_uri, member_id),
                event_type="HISTORICAL_CHECKOUT",
                event_time=evt_time,
                library_id="PRINCETON-SCO",
                book_id=item_uri,
                title=title,
                author=author,
                member_id=member_id,
                category="Historical Lending (1919-1962)",
                material_type="BOOK",
                quantity=1,
                source="HISTORICAL",
                dataset_id="princeton_events",
            )
            yield row_idx, evt
            yielded += 1
            if row_limit and yielded >= row_limit:
                return


def ingest_sf_library_usage(db: Session, csv_path: Path, chunk_size: int = 25000) -> dict[str, int]:
    """Aggregate SF Library Usage CSV into branch_metrics and patron_usage_metrics without storing PII."""
    branch_agg: dict[str, list[int]] = {}
    patron_agg: dict[tuple[str, str], list[int]] = {}
    total_rows = 0

    for chunk in pd.read_csv(csv_path, chunksize=chunk_size, low_memory=False):
        total_rows += len(chunk)
        for rec in chunk.to_dict(orient="records"):
            branch = _clean_str(rec.get("Home Library Definition"), "Unknown Branch")[:200]
            patron_type = _clean_str(rec.get("Patron Type Definition"), "General")[:150]
            age_range = _clean_str(rec.get("Age Range"), "Unknown")[:80]
            chk = max(0, _safe_int(rec.get("Total Checkouts"), 0))
            ren = max(0, _safe_int(rec.get("Total Renewals"), 0))

            b_acc = branch_agg.setdefault(branch, [0, 0, 0])
            b_acc[0] += 1
            b_acc[1] += chk
            b_acc[2] += ren

            p_acc = patron_agg.setdefault((patron_type, age_range), [0, 0, 0])
            p_acc[0] += 1
            p_acc[1] += chk
            p_acc[2] += ren

    db.execute(delete(BranchMetric).where(BranchMetric.dataset_id == "sf_library_usage"))
    db.execute(delete(PatronUsageMetric).where(PatronUsageMetric.dataset_id == "sf_library_usage"))

    for branch, (cnt, chk, ren) in branch_agg.items():
        db.add(
            BranchMetric(
                branch_name=branch,
                source_mode="HISTORICAL",
                dataset_id="sf_library_usage",
                patron_count=cnt,
                total_checkouts=chk,
                total_renewals=ren,
            )
        )

    for (ptype, age), (cnt, chk, ren) in patron_agg.items():
        db.add(
            PatronUsageMetric(
                patron_type=ptype,
                age_range=age,
                dataset_id="sf_library_usage",
                patron_count=cnt,
                total_checkouts=chk,
                total_renewals=ren,
            )
        )

    db.commit()
    return {"rows_processed": total_rows, "branches": len(branch_agg), "segments": len(patron_agg)}


def ingest_imls_pls_files(db: Session, raw_dir: Path) -> dict[str, int]:
    """Ingest IMLS PLS annual state-aggregated metrics for FY2019-FY2023."""
    db.execute(delete(InstitutionalStatistic).where(InstitutionalStatistic.country == "USA"))
    total_inserted = 0

    for year in ("2019", "2020", "2021", "2022", "2023"):
        csv_path = raw_dir / f"imls_pls_{year}.csv"
        if not csv_path.exists():
            continue
        state_totals: dict[str, dict[str, int]] = {}
        df = pd.read_csv(csv_path, low_memory=False, encoding_errors="replace")
        cols = {c.upper(): c for c in df.columns}
        st_col = cols.get("STABR")
        vis_col = cols.get("VISITS")
        cir_col = cols.get("TOTCIR")
        bk_col = cols.get("BKVOL")
        if not st_col:
            continue

        for _, row in df.iterrows():
            st = _clean_str(row.get(st_col), "UNK")
            acc = state_totals.setdefault(st, {"libs": 0, "visits": 0, "circ": 0, "books": 0})
            acc["libs"] += 1
            if vis_col:
                v = _safe_int(row.get(vis_col), 0)
                if v > 0:
                    acc["visits"] += v
            if cir_col:
                c = _safe_int(row.get(cir_col), 0)
                if c > 0:
                    acc["circ"] += c
            if bk_col:
                b = _safe_int(row.get(bk_col), 0)
                if b > 0:
                    acc["books"] += b

        for state_code, stats in state_totals.items():
            db.add(
                InstitutionalStatistic(
                    dataset_id=f"imls_pls_{year}",
                    country="USA",
                    region_or_state=state_code,
                    reporting_year=f"FY{year}",
                    institution_name=f"IMLS PLS {state_code} Public Libraries",
                    library_count=stats["libs"],
                    visits=stats["visits"],
                    circulation=stats["circ"],
                    collection_size=stats["books"],
                )
            )
            total_inserted += 1

    db.commit()
    return {"state_year_rows": total_inserted}


def ingest_india_library_stats(db: Session, csv_path: Path) -> dict[str, int]:
    """Ingest official India RRRLF state-wise public library statistics from PIB PRID=2204106."""
    db.execute(delete(InstitutionalStatistic).where(InstitutionalStatistic.country == "India"))
    count = 0
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_val = _clean_str(row.get("num_public_libraries"))
            lib_count = int(raw_val) if raw_val.isdigit() else None
            db.add(
                InstitutionalStatistic(
                    dataset_id="india_statewise_public_libraries",
                    country="India",
                    region_or_state=_clean_str(row.get("state_ut")),
                    reporting_year=_clean_str(row.get("reporting_period"), "2018-19"),
                    institution_name="State/UT Public Library Network (RRRLF)",
                    library_count=lib_count,
                    metrics_json={"raw_value": _clean_str(row.get("raw_value")), "notes": _clean_str(row.get("notes"))},
                )
            )
            count += 1
    db.commit()
    return {"states_loaded": count}
