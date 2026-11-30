"""Business rules for inventory: physical copy creation, barcode generation, and search."""

from django.db import transaction
from django.db.models import Prefetch, Q

from apps.audit import services as audit_services

from .models import BookCopy


class InventoryError(Exception):
    """Raised when an inventory action fails validation."""


def _next_barcode():
    """Generate a sequential unique barcode like LIB-000001."""
    last = BookCopy.objects.order_by("-id").first()
    next_num = (last.id + 1) if last else 1
    candidate = f"LIB-{next_num:06d}"
    while BookCopy.objects.filter(barcode=candidate).exists():
        next_num += 1
        candidate = f"LIB-{next_num:06d}"
    return candidate


@transaction.atomic
def add_copies(
    *,
    book,
    quantity=1,
    shelf_location="",
    acquired_on,
    source="Purchase",
    price=None,
    custom_barcode="",
    actor=None,
    ip_address="",
):
    """Create one or more physical BookCopy rows for a Book title."""
    if quantity < 1 or quantity > 50:
        raise InventoryError("Quantity must be between 1 and 50.")
    if custom_barcode and quantity > 1:
        raise InventoryError("A custom barcode can only be used when adding 1 copy.")
    if custom_barcode and BookCopy.objects.filter(barcode=custom_barcode.strip()).exists():
        raise InventoryError(f"Barcode '{custom_barcode}' already exists.")

    created = []
    for _ in range(quantity):
        barcode = custom_barcode.strip() if custom_barcode else _next_barcode()
        copy = BookCopy.objects.create(
            book=book,
            barcode=barcode,
            shelf_location=shelf_location.strip(),
            acquired_on=acquired_on,
            source=source.strip() or "Purchase",
            price=price,
        )
        created.append(copy)

    if actor is not None:
        audit_services.record(
            actor=actor,
            action="COPIES_ADDED",
            entity_type="Book",
            entity_id=book.pk,
            summary=f"Added {quantity} copy/copies of '{book.title}'",
            details={"barcodes": [c.barcode for c in created]},
            ip_address=ip_address,
        )
    return created


@transaction.atomic
def update_copy_status(copy, *, new_status, new_condition=None, notes="", actor=None, ip_address=""):
    """Update a physical copy's availability status or condition (e.g. repair/withdrawn)."""
    if copy.status == BookCopy.Status.ISSUED and new_status != BookCopy.Status.ISSUED:
        raise InventoryError("Cannot change status of a copy that is currently Issued.")

    old_status = copy.status
    copy.status = new_status
    if new_condition:
        copy.condition = new_condition
    if notes:
        copy.condition_notes = notes.strip()
    copy.save(update_fields=["status", "condition", "condition_notes", "updated_at"])

    if actor is not None:
        audit_services.record(
            actor=actor,
            action="COPY_UPDATED",
            entity_type="BookCopy",
            entity_id=copy.pk,
            summary=f"Copy {copy.barcode} status {old_status} → {new_status}",
            ip_address=ip_address,
        )
    return copy



def search_copies(*, query="", status="", item_type=""):
    """Search physical copies by barcode, book title, author, ISBN, or shelf."""
    from apps.circulation.models import Loan
    from apps.reading_room.models import ReadingSessionCopy

    open_loans_prefetch = Prefetch(
        "loans",
        queryset=Loan.objects.filter(status=Loan.Status.OPEN).select_related("member"),
        to_attr="active_loans",
    )
    open_reading_prefetch = Prefetch(
        "reading_usages",
        queryset=ReadingSessionCopy.objects.filter(returned_at__isnull=True).select_related(
            "session", "session__member"
        ),
        to_attr="active_reading_usages",
    )
    qs = (
        BookCopy.objects.filter(is_active=True)
        .select_related("book", "book__category")
        .prefetch_related("book__authors", open_loans_prefetch, open_reading_prefetch)
    )
    q = (query or "").strip()
    if q:
        qs = qs.filter(
            Q(barcode__icontains=q)
            | Q(book__title__icontains=q)
            | Q(book__isbn__icontains=q)
            | Q(book__authors__name__icontains=q)
            | Q(shelf_location__icontains=q)
        ).distinct()
    if status:
        qs = qs.filter(status=status)
        if status == BookCopy.Status.AVAILABLE:
            in_reading_room_ids = ReadingSessionCopy.objects.filter(
                returned_at__isnull=True
            ).values_list("copy_id", flat=True)
            qs = qs.exclude(pk__in=in_reading_room_ids)
    if item_type:
        qs = qs.filter(book__item_type=item_type)
    return qs.order_by("barcode")
