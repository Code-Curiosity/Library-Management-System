"""Thin views for catalog: public/staff search, book details, authors, categories."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip
from apps.circulation.models import LoanRule
from apps.inventory import services as inventory_services

from . import permissions, services
from .forms import AuthorForm, BookCreateForm, BookForm, CategoryForm
from .models import Author, Book, Category, ItemType


def book_list_view(request):
    """Searchable catalog (supports HTMX partial refresh for search-as-you-type)."""
    q = request.GET.get("q", "")
    item_type = request.GET.get("item_type", "")
    category_id = request.GET.get("category", "")
    books = services.search_books(
        query=q,
        item_type=item_type,
        category_id=category_id or None,
    )
    context = {
        "books": books[:100],
        "q": q,
        "item_type": item_type,
        "category_id": category_id,
        "categories": Category.objects.all(),
        "item_types": ItemType.choices,
    }
    if request.headers.get("HX-Request"):
        return render(request, "catalog/_book_table.html", context)
    return render(request, "catalog/book_list.html", context)


def book_detail_view(request, pk):
    """Show book details, physical copies, and applicable loan rules."""
    from django.db.models import Prefetch
    from apps.inventory.models import BookCopy
    from apps.reading_room.models import ReadingSessionCopy

    open_reading_prefetch = Prefetch(
        "copies__reading_usages",
        queryset=ReadingSessionCopy.objects.filter(returned_at__isnull=True).select_related(
            "session", "session__member"
        ),
        to_attr="active_reading_usages",
    )
    book = get_object_or_404(
        Book.objects.select_related("category").prefetch_related(
            "authors", "copies", open_reading_prefetch
        ),
        pk=pk,
    )
    member = getattr(request.user, "member", None) if request.user.is_authenticated else None
    member_rule = None
    if member:
        member_rule = LoanRule.objects.filter(
            member_type=member.member_type, item_type=book.item_type, is_active=True
        ).first()
    in_reading_ids = ReadingSessionCopy.objects.filter(
        returned_at__isnull=True
    ).values_list("copy_id", flat=True)
    available_count = (
        book.copies.filter(is_active=True, status=BookCopy.Status.AVAILABLE)
        .exclude(pk__in=in_reading_ids)
        .count()
    )
    return render(
        request,
        "catalog/book_detail.html",
        {
            "book": book,
            "member": member,
            "member_rule": member_rule,
            "available_count": available_count,
        },
    )


@require_permission_check(permissions.can_manage_catalog)
def book_create_view(request):
    form = BookCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data.copy()
        authors = data.pop("authors")
        initial_copies = data.pop("initial_copies") or 0
        shelf_location = data.pop("shelf_location") or ""
        with transaction.atomic():
            book = services.create_or_update_book(
                **data,
                authors_list=authors,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            created_copies = []
            if initial_copies > 0:
                created_copies = inventory_services.add_copies(
                    book=book,
                    quantity=initial_copies,
                    shelf_location=shelf_location,
                    acquired_on=timezone.localdate(),
                    actor=request.user,
                    ip_address=get_client_ip(request),
                )
        if created_copies:
            barcodes = ", ".join(c.barcode for c in created_copies)
            messages.success(
                request,
                f"Added '{book.title}' with {len(created_copies)} copy/copies ({barcodes}).",
            )
        else:
            messages.success(request, f"Added '{book.title}'.")
        return redirect("catalog:book_detail", pk=book.pk)
    return render(request, "catalog/book_form.html", {"form": form, "is_create": True})


@require_permission_check(permissions.can_manage_catalog)
def book_edit_view(request, pk):
    book = get_object_or_404(Book, pk=pk)
    initial = {
        "title": book.title,
        "subtitle": book.subtitle,
        "isbn": book.isbn,
        "authors": book.authors.all(),
        "category": book.category,
        "item_type": book.item_type,
        "price": book.price,
        "publisher": book.publisher,
        "edition": book.edition,
        "language": book.language,
        "publication_year": book.publication_year,
        "description": book.description,
    }
    form = BookForm(request.POST or None, initial=initial, book_pk=book.pk)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data.copy()
        authors = data.pop("authors")
        services.create_or_update_book(
            book=book,
            **data,
            authors_list=authors,
            actor=request.user,
            ip_address=get_client_ip(request),
        )
        messages.success(request, f"Updated '{book.title}'.")
        return redirect("catalog:book_detail", pk=book.pk)
    return render(request, "catalog/book_form.html", {"form": form, "book": book, "is_create": False})


@require_permission_check(permissions.can_manage_catalog)
def author_create_view(request):
    form = AuthorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        Author.objects.get_or_create(name=form.cleaned_data["name"].strip())
        messages.success(request, "Author saved.")
        return redirect("catalog:book_create")
    return render(request, "catalog/simple_form.html", {"form": form, "title": "Add Author"})


@require_permission_check(permissions.can_manage_catalog)
def category_create_view(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        Category.objects.get_or_create(
            name=form.cleaned_data["name"].strip(),
            defaults={"description": form.cleaned_data["description"].strip()},
        )
        messages.success(request, "Category saved.")
        return redirect("catalog:book_create")
    return render(request, "catalog/simple_form.html", {"form": form, "title": "Add Category"})
