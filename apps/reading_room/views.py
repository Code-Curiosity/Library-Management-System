"""Thin views for reading_room: check-in, check-out, and in-library reference copies."""

from decimal import Decimal

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip
from apps.core import services as core_services
from apps.inventory.models import BookCopy
from apps.members.models import Member

from . import permissions, services
from .forms import CheckInForm, ReferenceCopyForm
from .models import ReadingSession, ReadingSessionCopy


@require_permission_check(permissions.can_manage_reading_room)
def session_list_view(request):
    q = request.GET.get("q", "").strip()
    active_sessions = (
        ReadingSession.objects.filter(check_out__isnull=True)
        .select_related("member", "payment")
        .prefetch_related("copies_used__copy__book")
    )
    if q:
        active_sessions = active_sessions.filter(
            Q(member__member_no__icontains=q)
            | Q(member__full_name__icontains=q)
            | Q(member__phone__icontains=q)
            | Q(visitor_name__icontains=q)
            | Q(visitor_phone__icontains=q)
            | Q(seat_no__icontains=q)
            | Q(copies_used__copy__barcode__icontains=q)
            | Q(copies_used__copy__book__title__icontains=q)
        ).distinct()

    max_books = core_services.get_setting("reading_room_max_books", default=2)
    context = {
        "q": q,
        "active_sessions": active_sessions,
        "max_books": max_books,
        "conditions": BookCopy.Condition.choices,
    }
    if request.headers.get("HX-Request"):
        return render(request, "reading_room/_active_sessions_table.html", context)

    recent_sessions = (
        ReadingSession.objects.filter(check_out__isnull=False)
        .select_related("member", "payment")
        .prefetch_related("copies_used__copy__book")[:30]
    )
    context["recent_sessions"] = recent_sessions
    context["copy_form"] = ReferenceCopyForm()
    return render(request, "reading_room/session_list.html", context)


@require_permission_check(permissions.can_manage_reading_room)
def check_seat_view(request):
    """HTMX partial checking whether a seat is occupied and suggesting 2 nearby seats."""
    seat_no = request.GET.get("seat_no", "").strip()
    occupant, suggestions = services.check_seat_availability(seat_no)
    return render(
        request,
        "reading_room/_seat_status.html",
        {
            "seat_no": seat_no.upper(),
            "occupant": occupant,
            "suggestions": suggestions,
        },
    )


@require_permission_check(permissions.can_manage_reading_room)
def check_in_view(request):
    day_fee = core_services.get_setting("reading_day_fee", default=Decimal("50"))
    form = CheckInForm(request.POST or None)
    seat_suggestions = []
    occupied_seat = ""
    occupied_by = None

    if request.method == "POST" and form.is_valid():
        member_no = form.cleaned_data["member_no"].strip()
        member = None
        if member_no:
            member = Member.objects.filter(member_no=member_no).first()
            if member is None:
                form.add_error("member_no", "Member number not found.")
                return render(
                    request,
                    "reading_room/check_in.html",
                    {
                        "form": form,
                        "day_fee": day_fee,
                        "occupied_seats": sorted(services.get_occupied_seats().keys()),
                    },
                )
        try:
            session = services.check_in_reader(
                checked_in_by=request.user,
                member=member,
                visitor_name=form.cleaned_data["visitor_name"],
                visitor_phone=form.cleaned_data["visitor_phone"],
                visitor_id_type=form.cleaned_data["visitor_id_type"],
                visitor_id_number=form.cleaned_data["visitor_id_number"],
                seat_no=form.cleaned_data["seat_no"],
                payment_mode=form.cleaned_data["payment_mode"],
                ip_address=get_client_ip(request),
            )
            if session.payment:
                messages.success(
                    request,
                    f"Checked in walk-in visitor. Collected ₹{session.fee_amount} (Receipt: {session.payment.receipt_no}).",
                )
                return redirect(f"{reverse('payments:receipt', args=[session.payment.pk])}?next=reading_room")
            messages.success(request, f"Checked in member {member.member_no} (Free).")
            return redirect("reading_room:session_list")
        except services.SeatOccupiedError as exc:
            form.add_error("seat_no", str(exc))
            seat_suggestions = exc.suggestions
            occupied_seat = exc.seat_no
            occupied_by = exc.occupied_by
        except services.ReadingRoomError as exc:
            form.add_error(None, str(exc))

    return render(
        request,
        "reading_room/check_in.html",
        {
            "form": form,
            "day_fee": day_fee,
            "seat_suggestions": seat_suggestions,
            "occupied_seat": occupied_seat,
            "occupied_by": occupied_by,
            "occupied_seats": sorted(services.get_occupied_seats().keys()),
        },
    )


@require_POST
@require_permission_check(permissions.can_manage_reading_room)
def check_out_view(request, pk):
    session = get_object_or_404(ReadingSession, pk=pk)
    try:
        services.check_out_reader(session, actor=request.user, ip_address=get_client_ip(request))
        messages.success(request, f"Checked out Session #{session.pk}.")
        return redirect(f"{reverse('reading_room:session_receipt', args=[session.pk])}?auto=1")
    except services.ReadingRoomError as exc:
        messages.error(request, str(exc))
    return redirect("reading_room:session_list")


@require_permission_check(permissions.can_manage_reading_room)
def session_receipt_view(request, pk):
    """Printable Reading Room visit & check-out receipt."""
    session = get_object_or_404(
        ReadingSession.objects.select_related("member", "payment", "checked_in_by").prefetch_related(
            "copies_used__copy__book"
        ),
        pk=pk,
    )
    duration_minutes = None
    if session.check_out:
        duration_minutes = max(1, int((session.check_out - session.check_in).total_seconds() // 60))

    return render(
        request,
        "reading_room/session_receipt.html",
        {
            "session": session,
            "library_name": core_services.get_setting("library_name", default="Central Library"),
            "library_contact": core_services.get_setting("library_contact", default=""),
            "duration_minutes": duration_minutes,
            "auto_redirect": request.GET.get("auto") == "1",
        },
    )


@require_POST
@require_permission_check(permissions.can_manage_reading_room)
def add_reference_copy_view(request, pk):
    session = get_object_or_404(ReadingSession, pk=pk)
    form = ReferenceCopyForm(request.POST)
    if form.is_valid():
        copy = BookCopy.objects.filter(barcode=form.cleaned_data["barcode"].strip()).first()
        if copy is None:
            messages.error(request, "Copy barcode not found.")
        else:
            try:
                services.issue_in_library_copy(
                    session,
                    copy=copy,
                    actor=request.user,
                    ip_address=get_client_ip(request),
                )
                messages.success(
                    request, f"Logged '{copy.book.title}' ({copy.barcode}) to reading session."
                )
            except services.ReadingRoomError as exc:
                messages.error(request, str(exc))
    return redirect("reading_room:session_list")


@require_POST
@require_permission_check(permissions.can_manage_reading_room)
def return_reference_copy_view(request, copy_pk):
    session_copy = get_object_or_404(ReadingSessionCopy, pk=copy_pk)
    try:
        services.return_in_library_copy(
            session_copy,
            condition_at_return=request.POST.get("condition_at_return") or None,
            return_notes=request.POST.get("return_notes", ""),
            actor=request.user,
            ip_address=get_client_ip(request),
        )
        messages.success(request, "In-library copy returned to desk.")
    except services.ReadingRoomError as exc:
        messages.error(request, str(exc))
    return redirect("reading_room:session_list")
