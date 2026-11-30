"""Thin views for inventory: barcode search, add physical copies, and print labels."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.permissions import is_library_staff, require_permission_check
from apps.audit.services import get_client_ip
from apps.catalog.models import Book, ItemType

from . import permissions, services
from .forms import AddCopiesForm
from .models import BookCopy


@require_permission_check(is_library_staff)
def copy_list_view(request):
    """Search all physical barcodes and filter by availability status."""
    q = request.GET.get("q", "")
    status = request.GET.get("status", "")
    item_type = request.GET.get("item_type", "")
    copies = services.search_copies(query=q, status=status, item_type=item_type)[:150]
    context = {
        "copies": copies,
        "q": q,
        "status": status,
        "item_type": item_type,
        "statuses": BookCopy.Status.choices,
        "item_types": ItemType.choices,
    }
    if request.headers.get("HX-Request"):
        return render(request, "inventory/_copy_table.html", context)
    return render(request, "inventory/copy_list.html", context)


@require_permission_check(is_library_staff)
def copy_picker_view(request):
    """HTMX partial returning matching barcodes for Issue, Return, or Reading Room forms."""
    q = request.GET.get("q", "")
    status = request.GET.get("status", "")
    target_input = request.GET.get("target", "id_barcode")
    copies = services.search_copies(query=q, status=status)[:20]
    return render(
        request,
        "inventory/_copy_picker_results.html",
        {"copies": copies, "target_input": target_input},
    )


@require_permission_check(permissions.can_manage_inventory)
def add_copies_view(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    form = AddCopiesForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            created = services.add_copies(
                book=book,
                **form.cleaned_data,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.success(request, f"Added {len(created)} physical copy/copies.")
            return redirect("catalog:book_detail", pk=book.pk)
        except services.InventoryError as exc:
            form.add_error(None, str(exc))
    return render(request, "inventory/add_copies.html", {"book": book, "form": form})


@require_permission_check(permissions.can_manage_inventory)
def print_labels_view(request, book_pk):
    book = get_object_or_404(Book.objects.prefetch_related("copies"), pk=book_pk)
    return render(request, "inventory/print_labels.html", {"book": book})
