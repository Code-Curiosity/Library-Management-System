"""Thin views for reservations: list, place hold, cancel hold."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip
from apps.catalog.models import Book
from apps.members.models import Member

from . import permissions, services
from .models import Reservation


@require_permission_check(permissions.can_manage_reservations)
def reservation_list_view(request):
    holds = list(Reservation.objects.select_related("book", "member", "copy").order_by("-created_at")[:100])
    positions = {}
    book_counts = {}
    waiting_rows = (
        Reservation.objects.filter(status=Reservation.Status.WAITING)
        .order_by("created_at")
        .values_list("id", "book_id")
    )
    for hold_id, book_id in waiting_rows:
        pos = book_counts.get(book_id, 0) + 1
        book_counts[book_id] = pos
        positions[hold_id] = pos
    for h in holds:
        h.queue_pos = positions.get(h.pk)
    return render(request, "reservations/reservation_list.html", {"holds": holds})


@require_POST
@login_required
def place_reservation_view(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    member = getattr(request.user, "member", None)

    if member is None and permissions.can_manage_reservations(request.user):
        member_no = request.POST.get("member_no", "").strip()
        member = Member.objects.filter(member_no=member_no).first()

    if member is None:
        messages.error(request, "No member specified or linked to your account.")
        return redirect("catalog:book_detail", pk=book.pk)

    try:
        services.place_reservation(
            member=member,
            book=book,
            actor=request.user,
            ip_address=get_client_ip(request),
        )
        messages.success(request, f"Hold placed for '{book.title}'.")
    except services.ReservationError as exc:
        messages.error(request, str(exc))
    return redirect("catalog:book_detail", pk=book.pk)


@require_POST
@login_required
def cancel_reservation_view(request, pk):
    hold = get_object_or_404(Reservation.objects.select_related("member"), pk=pk)
    is_own = getattr(request.user, "member", None) == hold.member
    if not (is_own or permissions.can_manage_reservations(request.user)):
        raise PermissionDenied("You cannot cancel another member's hold.")
    try:
        services.cancel_reservation(hold, actor=request.user, ip_address=get_client_ip(request))
        messages.success(request, "Hold cancelled.")
    except services.ReservationError as exc:
        messages.error(request, str(exc))
    return redirect("members:portal" if is_own and not request.user.is_library_staff else "reservations:reservation_list")
