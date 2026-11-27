"""Book catalog, physical copies, reviews, and wishlist endpoints."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.operations import (
    Author,
    Book,
    BookCopy,
    Category,
    Review,
    User,
    Wishlist,
)
from backend.app.schemas.library import BookCreate, BookUpdate, CopyCreate, ReviewCreate
from backend.app.security.deps import get_current_user, get_optional_user, record_audit_log, require_roles
from backend.app.services.library_service import enqueue_outbox_event
from streaming.schemas.event_schema import LibraryEvent
from streaming.topic_config.topics import get_topic_names

router = APIRouter(prefix="/api", tags=["Books & Catalog"])


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "general"


def _serialize_book(book: Book, copies: list[BookCopy]) -> dict:
    available = sum(1 for c in copies if c.status == "available")
    return {
        "id": book.id,
        "isbn": book.isbn,
        "title": book.title,
        "subtitle": book.subtitle,
        "publisher": book.publisher,
        "publication_year": book.publication_year,
        "edition": book.edition,
        "language": book.language,
        "material_type": book.material_type,
        "description": book.description,
        "cover_image_url": book.cover_image_url,
        "subjects": book.subjects,
        "is_archived": book.is_archived,
        "authors": [a.name for a in book.authors],
        "categories": [c.name for c in book.categories],
        "total_copies": len(copies),
        "available_copies": available,
        "created_at": book.created_at,
    }


@router.get("/books/categories")
def list_categories(db: Session = Depends(get_db)) -> list[dict]:
    cats = db.scalars(select(Category).order_by(Category.name.asc())).all()
    return [{"id": c.id, "name": c.name, "slug": c.slug} for c in cats]


@router.get("/books/authors")
def list_authors(db: Session = Depends(get_db)) -> list[dict]:
    authors = db.scalars(select(Author).order_by(Author.name.asc()).limit(200)).all()
    return [{"id": a.id, "name": a.name} for a in authors]


@router.get("/books")
def list_books(
    q: str | None = None,
    category: str | None = None,
    author: str | None = None,
    material_type: str | None = None,
    available_only: bool = False,
    sort: str = Query(default="title", pattern="^(title|year_desc|newest)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> dict:
    """Search, filter, and paginate library books."""
    stmt = select(Book).where(Book.is_archived.is_(False))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Book.title.ilike(pattern),
                Book.isbn.ilike(pattern),
                Book.subjects.ilike(pattern),
                Book.authors.any(Author.name.ilike(pattern)),
            )
        )
    if category:
        stmt = stmt.where(Book.categories.any(Category.name.ilike(f"%{category.strip()}%")))
    if author:
        stmt = stmt.where(Book.authors.any(Author.name.ilike(f"%{author.strip()}%")))
    if material_type:
        stmt = stmt.where(func.upper(Book.material_type) == material_type.strip().upper())
    if available_only:
        stmt = stmt.where(Book.copies.any(BookCopy.status == "available"))

    if sort == "year_desc":
        stmt = stmt.order_by(Book.publication_year.desc().nullslast(), Book.title.asc())
    elif sort == "newest":
        stmt = stmt.order_by(Book.created_at.desc())
    else:
        stmt = stmt.order_by(Book.title.asc())

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    books = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()

    # Emit BOOK_SEARCHED telemetry into outbox when a real search query is submitted
    if q and q.strip():
        evt = LibraryEvent(
            event_id=str(uuid.uuid4()),
            event_type="BOOK_SEARCHED",
            event_time=datetime.now(timezone.utc),
            library_id="LIB-001",
            member_id=current_user.member_code if current_user else "anonymous",
            category=category or "Search",
            quantity=1,
            source="LIVE",
            metadata={"query": q.strip()[:120], "result_count": total},
        )
        enqueue_outbox_event(db, get_topic_names()["search"], f"SEARCH-{q.strip()[:32]}", evt)
        db.commit()

    items = []
    for b in books:
        copies = db.scalars(select(BookCopy).where(BookCopy.book_id == b.id)).all()
        items.append(_serialize_book(b, copies))

    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/books/{book_id}")
def get_book(book_id: int, db: Session = Depends(get_db)) -> dict:
    """Return full book metadata, physical copy statuses, and member reviews."""
    book = db.scalar(select(Book).where(Book.id == book_id))
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    copies = db.scalars(select(BookCopy).where(BookCopy.book_id == book.id).order_by(BookCopy.id.asc())).all()
    reviews = db.scalars(select(Review).where(Review.book_id == book.id).order_by(Review.created_at.desc())).all()

    data = _serialize_book(book, copies)
    data["copies"] = [
        {
            "id": c.id,
            "accession_number": c.accession_number,
            "barcode": c.barcode,
            "shelf_number": c.shelf_number,
            "rack_number": c.rack_number,
            "condition": c.condition,
            "status": c.status,
        }
        for c in copies
    ]
    data["reviews"] = [
        {
            "id": r.id,
            "user_name": r.user.full_name if r.user else "Member",
            "rating": r.rating,
            "comment": r.comment,
            "created_at": r.created_at,
        }
        for r in reviews
    ]
    return data


@router.post("/books", status_code=status.HTTP_201_CREATED)
def create_book(
    req: BookCreate,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    """Create a new book title with authors, categories, and initial physical copies."""
    if req.isbn and db.scalar(select(Book).where(Book.isbn == req.isbn)):
        raise HTTPException(status_code=409, detail="Book with this ISBN already exists")

    book = Book(
        isbn=req.isbn,
        title=req.title.strip(),
        subtitle=req.subtitle,
        publisher=req.publisher,
        publication_year=req.publication_year,
        edition=req.edition,
        language=req.language,
        material_type=req.material_type.upper(),
        description=req.description,
        cover_image_url=req.cover_image_url,
        subjects=req.subjects,
    )

    for a_name in req.authors:
        clean = a_name.strip()
        if not clean:
            continue
        author = db.scalar(select(Author).where(Author.name == clean))
        if not author:
            author = Author(name=clean)
            db.add(author)
            db.flush()
        book.authors.append(author)

    for c_name in req.categories:
        clean = c_name.strip()
        if not clean:
            continue
        cat = db.scalar(select(Category).where(Category.name == clean))
        if not cat:
            cat = Category(name=clean, slug=_slugify(clean))
            db.add(cat)
            db.flush()
        book.categories.append(cat)

    db.add(book)
    db.flush()

    copies: list[BookCopy] = []
    for i in range(1, req.initial_copies + 1):
        copy = BookCopy(
            book_id=book.id,
            library_id=1,
            accession_number=f"ACC-{book.id:05d}-{i}",
            barcode=f"LBX{book.id:05d}{i}",
            shelf_number=f"S-{(book.id % 8) + 1}",
            rack_number=f"R-{i}",
            condition="new",
            status="available",
        )
        db.add(copy)
        copies.append(copy)

    record_audit_log(db, actor.id, "BOOK_CREATED", entity_type="book", entity_id=str(book.id))
    evt = LibraryEvent(
        event_id=str(uuid.uuid4()),
        event_type="BOOK_ADDED",
        event_time=datetime.now(timezone.utc),
        library_id="LIB-001",
        book_id=f"BOOK-{book.id}",
        title=book.title,
        category=req.categories[0] if req.categories else "General",
        material_type=book.material_type,
        quantity=max(1, req.initial_copies),
        source="LIVE",
    )
    enqueue_outbox_event(db, get_topic_names()["inventory"], f"BOOK-{book.id}", evt)
    db.commit()
    db.refresh(book)
    return _serialize_book(book, copies)


@router.patch("/books/{book_id}")
def update_book(
    book_id: int,
    req: BookUpdate,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    book = db.scalar(select(Book).where(Book.id == book_id))
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    for field in ("title", "publisher", "publication_year", "material_type", "description", "subjects", "is_archived"):
        val = getattr(req, field)
        if val is not None:
            setattr(book, field, val)
    record_audit_log(db, actor.id, "BOOK_UPDATED", entity_type="book", entity_id=str(book.id))
    db.commit()
    copies = db.scalars(select(BookCopy).where(BookCopy.book_id == book.id)).all()
    return _serialize_book(book, copies)


@router.delete("/books/{book_id}")
def archive_book(
    book_id: int,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    """Safely archive a book without breaking historical loan integrity."""
    book = db.scalar(select(Book).where(Book.id == book_id))
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    book.is_archived = True
    record_audit_log(db, actor.id, "BOOK_ARCHIVED", entity_type="book", entity_id=str(book.id))
    db.commit()
    return {"id": book.id, "is_archived": True}


@router.post("/books/{book_id}/copies", status_code=status.HTTP_201_CREATED)
def add_book_copy(
    book_id: int,
    req: CopyCreate,
    actor: User = Depends(require_roles("Admin", "Librarian")),
    db: Session = Depends(get_db),
) -> dict:
    book = db.scalar(select(Book).where(Book.id == book_id))
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if db.scalar(select(BookCopy).where(or_(BookCopy.accession_number == req.accession_number, BookCopy.barcode == req.barcode))):
        raise HTTPException(status_code=409, detail="Accession number or barcode already exists")

    copy = BookCopy(
        book_id=book.id,
        library_id=req.library_id,
        accession_number=req.accession_number,
        barcode=req.barcode,
        shelf_number=req.shelf_number,
        rack_number=req.rack_number,
        condition=req.condition,
        status="available",
    )
    db.add(copy)
    db.flush()
    enqueue_outbox_event(
        db,
        get_topic_names()["inventory"],
        f"BOOK-{book.id}",
        LibraryEvent(
            event_id=str(uuid.uuid4()),
            event_type="INVENTORY_UPDATED",
            event_time=datetime.now(timezone.utc),
            library_id=f"LIB-{req.library_id:03d}",
            book_id=f"BOOK-{book.id}",
            title=book.title,
            quantity=1,
            source="LIVE",
            metadata={"copy_id": copy.id, "barcode": copy.barcode},
        ),
    )
    record_audit_log(db, actor.id, "BOOK_COPY_ADDED", entity_type="book_copy", entity_id=str(copy.id))
    db.commit()
    return {"id": copy.id, "accession_number": copy.accession_number, "barcode": copy.barcode, "status": copy.status}


@router.post("/books/{book_id}/reviews", status_code=status.HTTP_201_CREATED)
def create_review(
    book_id: int,
    req: ReviewCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    book = db.scalar(select(Book).where(Book.id == book_id))
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    existing = db.scalar(select(Review).where(Review.book_id == book_id, Review.user_id == user.id))
    if existing:
        existing.rating = req.rating
        existing.comment = req.comment
    else:
        db.add(Review(book_id=book_id, user_id=user.id, rating=req.rating, comment=req.comment))
    db.commit()
    return {"book_id": book_id, "rating": req.rating, "comment": req.comment}


@router.post("/books/{book_id}/wishlist", status_code=status.HTTP_201_CREATED)
def add_to_wishlist(book_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if not db.scalar(select(Book).where(Book.id == book_id)):
        raise HTTPException(status_code=404, detail="Book not found")
    if not db.scalar(select(Wishlist).where(Wishlist.user_id == user.id, Wishlist.book_id == book_id)):
        db.add(Wishlist(user_id=user.id, book_id=book_id))
        db.commit()
    return {"book_id": book_id, "wishlisted": True}


@router.delete("/books/{book_id}/wishlist")
def remove_from_wishlist(book_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(Wishlist).where(Wishlist.user_id == user.id, Wishlist.book_id == book_id))
    if row:
        db.delete(row)
        db.commit()
    return {"book_id": book_id, "wishlisted": False}


@router.get("/wishlist")
def get_my_wishlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    items = db.scalars(select(Wishlist).where(Wishlist.user_id == user.id).order_by(Wishlist.added_at.desc())).all()
    return [
        {
            "book_id": w.book_id,
            "title": w.book.title if w.book else "",
            "authors": [a.name for a in w.book.authors] if w.book else [],
            "added_at": w.added_at,
        }
        for w in items
    ]
