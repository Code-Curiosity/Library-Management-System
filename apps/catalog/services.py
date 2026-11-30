"""Business rules for catalog: books, managed authors/categories, and search."""

from django.db import transaction
from django.db.models import Count, Q

from apps.audit import services as audit_services
from apps.inventory.models import BookCopy

from .models import Author, Book, Category


@transaction.atomic
def create_or_update_book(
    *,
    book=None,
    title,
    isbn="",
    subtitle="",
    authors_list=None,
    publisher="",
    edition="",
    language="English",
    publication_year=None,
    category,
    item_type,
    price,
    description="",
    actor=None,
    ip_address="",
):
    """Create or update a Book title and attach managed Author records."""
    clean_isbn = (isbn or "").strip() or None
    is_new = book is None
    if is_new:
        book = Book.objects.create(
            isbn=clean_isbn,
            title=title.strip(),
            subtitle=subtitle.strip(),
            publisher=publisher.strip(),
            edition=edition.strip(),
            language=language.strip() or "English",
            publication_year=publication_year,
            category=category,
            item_type=item_type,
            price=price,
            description=description.strip(),
        )
    else:
        book.isbn = clean_isbn
        book.title = title.strip()
        book.subtitle = subtitle.strip()
        book.publisher = publisher.strip()
        book.edition = edition.strip()
        book.language = language.strip() or "English"
        book.publication_year = publication_year
        book.category = category
        book.item_type = item_type
        book.price = price
        book.description = description.strip()
        book.save()

    if authors_list is not None:
        book.authors.set(authors_list)

    if actor is not None:
        audit_services.record(
            actor=actor,
            action="BOOK_CREATED" if is_new else "BOOK_UPDATED",
            entity_type="Book",
            entity_id=book.pk,
            summary=f"{'Added' if is_new else 'Updated'} title '{book.title}'",
            ip_address=ip_address,
        )
    return book


def search_books(*, query="", item_type="", category_id=None):
    """Search active books with computed total and available copy counts."""
    from apps.reading_room.models import ReadingSessionCopy

    in_reading_room_ids = ReadingSessionCopy.objects.filter(
        returned_at__isnull=True
    ).values_list("copy_id", flat=True)
    qs = (
        Book.objects.filter(is_active=True)
        .select_related("category")
        .prefetch_related("authors")
        .annotate(
            total_copies=Count("copies", filter=Q(copies__is_active=True), distinct=True),
            available_copies=Count(
                "copies",
                filter=Q(copies__is_active=True, copies__status=BookCopy.Status.AVAILABLE)
                & ~Q(copies__id__in=in_reading_room_ids),
                distinct=True,
            ),
        )
    )
    q = (query or "").strip()
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(isbn__icontains=q)
            | Q(authors__name__icontains=q)
            | Q(category__name__icontains=q)
        ).distinct()
    if item_type:
        qs = qs.filter(item_type=item_type)
    if category_id:
        qs = qs.filter(category_id=category_id)
    return qs.order_by("title")
