"""Idempotent database seeding service for LibriX."""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.models.operations import (
    Author,
    Book,
    BookCopy,
    Category,
    Library,
    LibrarySetting,
    Role,
    User,
)
from backend.app.models.streaming import DatasetSource
from backend.app.security.passwords import hash_password


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "general"


def seed_roles_and_settings(db: Session) -> dict[str, Role]:
    """Ensure core roles, default libraries, and policy settings exist."""
    role_defs = {
        "Admin": "Full system administration, datasets, Kafka monitoring, ML & benchmarks",
        "Librarian": "Operational catalog, physical copies, member approvals, loans, returns, fines",
        "Student": "Catalog browsing, reservations, personal loans, wishlist, reviews",
    }
    roles: dict[str, Role] = {}
    for name, desc in role_defs.items():
        role = db.scalar(select(Role).where(Role.name == name))
        if not role:
            role = Role(name=name, description=desc)
            db.add(role)
            db.flush()
        roles[name] = role

    libraries_data = [
        {
            "code": "LIB-001",
            "name": "LibriX Central Knowledge Hub",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "India",
            "address": "Sector 4, Knowledge Corridor",
        },
        {
            "code": "LIB-002",
            "name": "LibriX Research & Archive Annex",
            "city": "Pune",
            "state": "Maharashtra",
            "country": "India",
            "address": "Innovation Park, Academic Wing",
        },
    ]
    for lib_info in libraries_data:
        if not db.scalar(select(Library).where(Library.code == lib_info["code"])):
            db.add(Library(**lib_info))

    settings_obj = get_settings()
    defaults = [
        ("borrow_duration_days", str(settings_obj.default_borrow_days), "Default borrowing duration in days"),
        ("max_active_loans", str(settings_obj.max_active_loans), "Maximum concurrent active loans per member"),
        ("fine_per_overdue_day", f"{settings_obj.fine_per_overdue_day:.2f}", "Overdue fine per day in INR"),
        ("max_overdue_fine", f"{settings_obj.max_overdue_fine:.2f}", "Maximum fine cap per overdue loan in INR"),
        ("reservation_hold_days", "3", "Days a ready reservation is held before expiration"),
    ]
    for key, val, desc in defaults:
        if not db.scalar(select(LibrarySetting).where(LibrarySetting.key == key)):
            db.add(LibrarySetting(key=key, value=val, description=desc))

    db.flush()
    return roles


def seed_users(db: Session, roles: dict[str, Role]) -> None:
    """Seed initial administrator and optional restricted demo accounts."""
    settings = get_settings()
    main_lib = db.scalar(select(Library).where(Library.code == "LIB-001"))

    if not db.scalar(select(User).where(User.email == settings.admin_email)):
        db.add(
            User(
                library_id=main_lib.id if main_lib else None,
                role_id=roles["Admin"].id,
                member_code="ADM-0001",
                email=settings.admin_email,
                full_name=settings.admin_full_name,
                password_hash=hash_password(settings.admin_password),
                status="active",
                department="System Architecture & Big Data",
                is_demo_restricted=False,
            )
        )

    if settings.seed_demo_users:
        if not db.scalar(select(User).where(User.email == settings.librarian_email)):
            db.add(
                User(
                    library_id=main_lib.id if main_lib else None,
                    role_id=roles["Librarian"].id,
                    member_code="LIB-0001",
                    email=settings.librarian_email,
                    full_name="Aarav Kulkarni (Demo Librarian)",
                    password_hash=hash_password(settings.librarian_password),
                    status="active",
                    department="Circulation & Inventory",
                    is_demo_restricted=False,
                )
            )
        if not db.scalar(select(User).where(User.email == settings.student_email)):
            db.add(
                User(
                    library_id=main_lib.id if main_lib else None,
                    role_id=roles["Student"].id,
                    member_code="STU-0001",
                    email=settings.student_email,
                    full_name="Ananya Sharma (Demo Student)",
                    password_hash=hash_password(settings.student_password),
                    status="active",
                    department="Computer Science & Engineering",
                    is_demo_restricted=False,
                )
            )
    db.flush()


def sync_dataset_manifest(db: Session) -> None:
    """Register official datasets from datasets/dataset_manifest.json if present."""
    manifest_path = Path(__file__).resolve().parents[3] / "datasets" / "dataset_manifest.json"
    if not manifest_path.exists():
        return

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    for item in payload.get("datasets", []):
        existing = db.scalar(
            select(DatasetSource).where(DatasetSource.dataset_key == item["dataset_id"])
        )
        schema_summary = {"columns": item.get("columns", []), "total_columns": item.get("total_columns", len(item.get("columns", [])))}
        if existing:
            existing.verified_row_count = item.get("rows")
            existing.file_size_bytes = item.get("size_bytes")
            existing.sha256_checksum = item.get("sha256")
            existing.schema_summary = schema_summary
            existing.last_inspected_at = datetime.now(timezone.utc)
        else:
            db.add(
                DatasetSource(
                    dataset_key=item["dataset_id"],
                    name=item["dataset_id"].replace("_", " ").title(),
                    publisher=item["publisher"],
                    source_url=item["url"],
                    license=item["license"],
                    reporting_period=item.get("reporting_period"),
                    filename=item["file"],
                    file_size_bytes=item.get("size_bytes"),
                    sha256_checksum=item.get("sha256"),
                    verified_row_count=item.get("rows"),
                    schema_summary=schema_summary,
                    limitations=item.get("limitations"),
                    last_inspected_at=datetime.now(timezone.utc),
                )
            )
    db.flush()


def seed_initial_catalog(db: Session) -> None:
    """Seed 250+ operational books and physical copies using genuine official dataset titles."""
    existing_count = db.query(Book.id).count()
    if existing_count >= 200:
        return

    main_lib = db.scalar(select(Library).where(Library.code == "LIB-001"))
    if not main_lib:
        return

    settings = get_settings()
    raw_dir = settings.dataset_dir_path
    seed_records: list[dict] = []
    existing_titles = {t[0].lower() for t in db.query(Book.title).all()}

    # 1. Extract 180 diverse genuine titles from Seattle monthly checkouts if downloaded
    seattle_csv = raw_dir / "seattle_checkouts_monthly.csv"
    if seattle_csv.exists():
        seen_titles: set[str] = set(existing_titles)
        with seattle_csv.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                title = (row.get("title") or "").strip()
                if not title or title.lower() in seen_titles or len(title) > 200:
                    continue
                if (row.get("materialtype") or "").upper() not in ("BOOK", "EBOOK", "AUDIOBOOK"):
                    continue
                seen_titles.add(title.lower())
                isbn = (row.get("isbn") or "").split(",")[0].strip()[:30] or None
                pub_year_raw = (row.get("publicationyear") or "").strip()
                pub_year = int(m.group(0)) if (m := re.search(r"(19|20)\d{2}", pub_year_raw)) else None
                subjects = (row.get("subjects") or "General").strip()
                category = subjects.split(",")[0].strip()[:120] or "General"
                seed_records.append(
                    {
                        "title": title,
                        "author": (row.get("creator") or "Unknown Author").strip()[:200] or "Unknown Author",
                        "isbn": isbn,
                        "publisher": (row.get("publisher") or "").strip()[:200] or None,
                        "publication_year": pub_year,
                        "material_type": (row.get("materialtype") or "BOOK").strip()[:32],
                        "category": category,
                        "subjects": subjects[:500],
                        "description": f"Cataloged from Seattle Public Library official circulation records. Subjects: {subjects[:240]}",
                    }
                )
                if len(seed_records) >= 180:
                    break

    # 2. Extract 70 genuine literary classics from Princeton Shakespeare & Co. if downloaded
    princeton_csv = raw_dir / "princeton_books.csv"
    if princeton_csv.exists():
        with princeton_csv.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            added_p = 0
            for row in reader:
                title = (row.get("title") or "").strip()
                author = (row.get("author") or "").strip()
                if not title or not author or title.lower() in existing_titles:
                    continue
                existing_titles.add(title.lower())
                pub_year_raw = (row.get("year") or "").strip()
                pub_year = int(pub_year_raw) if pub_year_raw.isdigit() else None
                cat = (row.get("genre_category") or "Classic Literature").strip()[:120] or "Classic Literature"
                seed_records.append(
                    {
                        "title": title[:400],
                        "author": author[:200],
                        "isbn": None,
                        "publisher": "Shakespeare and Company Archive",
                        "publication_year": pub_year,
                        "material_type": "BOOK",
                        "category": cat,
                        "subjects": f"{cat}, Historical Collection",
                        "description": f"Historical lending edition from Princeton University Shakespeare and Company Project (1919-1962). Borrow events recorded: {row.get('borrow_count', '0')}.",
                    }
                )
                added_p += 1
                if added_p >= 70:
                    break

    # 3. Minimal deterministic fallback only if raw datasets are absent (e.g., CI unit test env)
    if not seed_records and existing_count == 0:
        seed_records = [
            {
                "title": "Designing Data-Intensive Applications",
                "author": "Martin Kleppmann",
                "isbn": "9781449373320",
                "publisher": "O'Reilly Media",
                "publication_year": 2017,
                "material_type": "BOOK",
                "category": "Distributed Systems",
                "subjects": "Distributed Systems, Databases, Event Streaming",
                "description": "Foundational reference on reliable, scalable, and maintainable data systems.",
            },
            {
                "title": "Kafka: The Definitive Guide",
                "author": "Gwen Shapira",
                "isbn": "9781492043089",
                "publisher": "O'Reilly Media",
                "publication_year": 2021,
                "material_type": "BOOK",
                "category": "Big Data",
                "subjects": "Apache Kafka, Event Streaming, Real-Time Pipelines",
                "description": "Real-time data and stream processing at scale using Apache Kafka.",
            },
        ]

    seen_isbns: set[str] = {i[0] for i in db.query(Book.isbn).filter(Book.isbn.isnot(None)).all()}
    author_cache: dict[str, Author] = {a.name: a for a in db.scalars(select(Author)).all()}
    cat_cache: dict[str, Category] = {c.name: c for c in db.scalars(select(Category)).all()}

    start_idx = existing_count + 1
    for idx, rec in enumerate(seed_records, start=start_idx):
        isbn = rec["isbn"]
        if isbn and isbn in seen_isbns:
            isbn = None
        if isbn:
            seen_isbns.add(isbn)

        author_name = rec["author"]
        if author_name not in author_cache:
            a_obj = db.scalar(select(Author).where(Author.name == author_name))
            if not a_obj:
                a_obj = Author(name=author_name)
                db.add(a_obj)
                db.flush()
            author_cache[author_name] = a_obj

        cat_name = rec["category"]
        if cat_name not in cat_cache:
            c_obj = db.scalar(select(Category).where(Category.name == cat_name))
            if not c_obj:
                c_obj = Category(name=cat_name, slug=_slugify(cat_name))
                db.add(c_obj)
                db.flush()
            cat_cache[cat_name] = c_obj

        book = Book(
            isbn=isbn,
            title=rec["title"],
            publisher=rec["publisher"],
            publication_year=rec["publication_year"],
            material_type=rec["material_type"],
            description=rec["description"],
            subjects=rec["subjects"],
        )
        book.authors.append(author_cache[author_name])
        book.categories.append(cat_cache[cat_name])
        db.add(book)
        db.flush()

        # Create 3 physical copies per book so borrowing/reservations/inventory work out of the box
        for copy_num in range(1, 4):
            db.add(
                BookCopy(
                    book_id=book.id,
                    library_id=main_lib.id,
                    accession_number=f"ACC-{idx:04d}-{copy_num}",
                    barcode=f"LBX{idx:05d}{copy_num}",
                    shelf_number=f"S-{(idx % 8) + 1}",
                    rack_number=f"R-{(copy_num % 4) + 1}",
                    condition="good",
                    status="available",
                )
            )
    db.flush()


def seed_initial_analytics(db: Session) -> None:
    """Populate initial official analytics from downloaded datasets if analytics tables are empty."""
    from backend.app.models.analytics import InstitutionalStatistic, MonthlyMetric
    from data_engineering.adapters.official_adapters import (
        ingest_india_library_stats,
        iter_seattle_monthly_events,
    )
    from streaming.processors.event_processor import process_raw_message

    settings = get_settings()
    raw_dir = settings.dataset_dir_path

    if db.scalar(select(InstitutionalStatistic.id).limit(1)) is None:
        india_csv = raw_dir / "india_statewise_public_libraries.csv"
        if india_csv.exists():
            ingest_india_library_stats(db, india_csv)

    if db.scalar(select(MonthlyMetric.year_month).limit(1)) is None:
        seattle_csv = raw_dir / "seattle_checkouts_monthly.csv"
        if seattle_csv.exists():
            for _, evt in iter_seattle_monthly_events(seattle_csv, chunk_size=1000, row_limit=400):
                process_raw_message(
                    db=db,
                    raw_bytes=evt.model_dump_json().encode("utf-8"),
                    consumer_group="librix-seed-bootstrap",
                    topic="library.historical.v1",
                )


def run_seed(db: Session) -> None:
    """Execute full idempotent seed sequence."""
    roles = seed_roles_and_settings(db)
    seed_users(db, roles)
    sync_dataset_manifest(db)
    seed_initial_catalog(db)
    seed_initial_analytics(db)
    db.commit()
