"""Business rules for reservations: title hold queue, ready hold, and expiry."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit_services
from apps.circulation.models import Loan, LoanRule
from apps.core import services as core_services
from apps.inventory.models import BookCopy
from apps.members.models import Member
from apps.notifications import services as notification_services

from .models import Reservation


class ReservationError(Exception):
    """Raised when a hold cannot be placed or cancelled."""


def get_queue_position(reservation):
    """Return 1-based queue position among WAITING holds for the same title."""
    if reservation.status != Reservation.Status.WAITING:
        return None
    ahead = Reservation.objects.filter(
        book=reservation.book,
        status=Reservation.Status.WAITING,
        created_at__lt=reservation.created_at,
    ).count()
    return ahead + 1


@transaction.atomic
def place_reservation(*, member, book, actor=None, ip_address=""):
    """Place a first-come hold on a Book title when no copy is available."""
    from apps.circulation.services import ensure_default_loan_rules

    ensure_default_loan_rules()
    today = timezone.localdate()
    if member.status != Member.Status.ACTIVE or (member.valid_until and member.valid_until < today):
        raise ReservationError("Only active, non-expired members can place holds.")

    if Loan.objects.filter(member=member, book=book, status=Loan.Status.OPEN).exists():
        raise ReservationError("You already have a copy of this book on loan.")

    rule = LoanRule.objects.filter(
        member_type=member.member_type,
        item_type=book.item_type,
        is_active=True,
    ).first()
    if not rule or not rule.can_borrow or rule.in_library_only or rule.max_holds <= 0:
        raise ReservationError("Holds are not allowed for this member type and item type.")

    active_holds = Reservation.objects.filter(
        member=member,
        status__in=[Reservation.Status.WAITING, Reservation.Status.READY],
    ).count()
    if active_holds >= rule.max_holds:
        raise ReservationError(f"Maximum active holds ({rule.max_holds}) reached.")

    if Reservation.objects.filter(
        member=member,
        book=book,
        status__in=[Reservation.Status.WAITING, Reservation.Status.READY],
    ).exists():
        raise ReservationError("You already have an active hold on this title.")

    if BookCopy.objects.filter(book=book, is_active=True, status=BookCopy.Status.AVAILABLE).exists():
        raise ReservationError("A copy is currently available on the shelf — no hold needed.")

    hold = Reservation.objects.create(book=book, member=member)
    audit_services.record(
        actor=actor or member.user,
        action="RESERVATION_PLACED",
        entity_type="Reservation",
        entity_id=hold.pk,
        summary=f"{member.member_no} reserved '{book.title}'",
        ip_address=ip_address,
    )
    return hold


@transaction.atomic
def assign_next_hold_on_return(copy):
    """Assign a returned copy to the oldest WAITING hold, or return False if queue is empty."""
    next_hold = (
        Reservation.objects.select_for_update()
        .filter(book=copy.book, status=Reservation.Status.WAITING)
        .order_by("created_at")
        .first()
    )
    if next_hold is None:
        return False

    pickup_days = core_services.get_setting("hold_pickup_days", default=2)
    now = timezone.now()
    ready_until = timezone.localdate() + timedelta(days=pickup_days)

    next_hold.status = Reservation.Status.READY
    next_hold.copy = copy
    next_hold.ready_at = now
    next_hold.ready_until = ready_until
    next_hold.save(update_fields=["status", "copy", "ready_at", "ready_until"])

    copy.status = BookCopy.Status.RESERVED
    copy.save(update_fields=["status", "updated_at"])

    if next_hold.member.email:
        notification_services.send_notification(
            member=next_hold.member,
            template_code="HOLD_READY",
            to_address=next_hold.member.email,
            context={
                "member_name": next_hold.member.full_name,
                "book_title": copy.book.title,
                "ready_until": str(ready_until),
            },
            dedupe_key=f"HOLD_READY-{next_hold.pk}",
        )
    return True


@transaction.atomic
def cancel_reservation(reservation, *, actor, ip_address=""):
    """Cancel a WAITING or READY reservation and free/reassign its held copy if any."""
    if reservation.status not in (Reservation.Status.WAITING, Reservation.Status.READY):
        raise ReservationError("Only active holds can be cancelled.")

    held_copy = reservation.copy
    reservation.status = Reservation.Status.CANCELLED
    reservation.copy = None
    reservation.save(update_fields=["status", "copy"])

    if held_copy is not None and held_copy.status == BookCopy.Status.RESERVED:
        if not assign_next_hold_on_return(held_copy):
            held_copy.status = BookCopy.Status.AVAILABLE
            held_copy.save(update_fields=["status", "updated_at"])

    audit_services.record(
        actor=actor,
        action="RESERVATION_CANCELLED",
        entity_type="Reservation",
        entity_id=reservation.pk,
        summary=f"Cancelled hold #{reservation.pk} for {reservation.member.member_no}",
        ip_address=ip_address,
    )
    return reservation


@transaction.atomic
def expire_ready_holds(as_of_date=None):
    """Expire READY holds past ready_until and pass each copy to the next WAITING member."""
    today = as_of_date or timezone.localdate()
    expired_list = list(
        Reservation.objects.select_for_update(of=("self",))
        .filter(status=Reservation.Status.READY, ready_until__lt=today)
        .select_related("copy")
    )
    count = 0
    for hold in expired_list:
        held_copy = hold.copy
        hold.status = Reservation.Status.EXPIRED
        hold.copy = None
        hold.save(update_fields=["status", "copy"])
        count += 1
        if held_copy is not None and held_copy.status == BookCopy.Status.RESERVED:
            if not assign_next_hold_on_return(held_copy):
                held_copy.status = BookCopy.Status.AVAILABLE
                held_copy.save(update_fields=["status", "updated_at"])
    return count
