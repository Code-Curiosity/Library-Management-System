"""Business rules for reading_room: member/walk-in check-in, day pass fee, ref copies."""

import math
import re
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit_services
from apps.core import services as core_services
from apps.members import services as member_services
from apps.members.models import Member
from apps.payments import services as payment_services
from apps.payments.models import Payment

from .models import ReadingSession, ReadingSessionCopy


class ReadingRoomError(Exception):
    """Raised when a reading room rule fails."""


class SeatOccupiedError(ReadingRoomError):
    """Raised when a requested seat is already taken, carrying 2 nearby free suggestions."""

    def __init__(self, seat_no, occupied_by, suggestions):
        self.seat_no = seat_no
        self.occupied_by = occupied_by
        self.suggestions = suggestions
        sugg_text = ", ".join(suggestions) if suggestions else "none"
        super().__init__(
            f"Seat {seat_no} is already occupied by {occupied_by}. "
            f"Nearby free seats: {sugg_text}."
        )


def get_occupied_seats():
    """Return a dict mapping uppercase seat_no -> active ReadingSession."""
    active = ReadingSession.objects.filter(
        check_out__isnull=True
    ).exclude(seat_no="").select_related("member")
    return {s.seat_no.strip().upper(): s for s in active}


def suggest_nearby_seats(requested_seat, occupied_map, count=2):
    """Find up to `count` nearest unoccupied seat labels near `requested_seat`."""
    clean = (requested_seat or "").strip().upper()
    taken = {k.upper() for k in occupied_map.keys()}
    if clean:
        taken.add(clean)

    match = re.match(r"^(.*?)(\d+)$", clean)
    suggestions = []
    if match:
        prefix, num_str = match.group(1), match.group(2)
        num = int(num_str)
        width = len(num_str) if num_str.startswith("0") else 0
        delta = 1
        while len(suggestions) < count and delta <= 100:
            for candidate_num in (num - delta, num + delta):
                if candidate_num < 1:
                    continue
                formatted = f"{candidate_num:0{width}d}" if width else str(candidate_num)
                label = f"{prefix}{formatted}"
                if label.upper() not in taken:
                    suggestions.append(label)
                    taken.add(label.upper())
                    if len(suggestions) == count:
                        break
            delta += 1
    else:
        idx = 1
        base = clean or "S-"
        while len(suggestions) < count and idx <= 100:
            label = f"{base}-{idx}" if clean else f"S-{idx:02d}"
            if label.upper() not in taken:
                suggestions.append(label)
                taken.add(label.upper())
            idx += 1
    return suggestions


def check_seat_availability(seat_no):
    """Return (occupant_session_or_None, nearby_suggestions_list) for a seat."""
    clean_seat = (seat_no or "").strip().upper()
    if not clean_seat:
        return None, []
    occupied_map = get_occupied_seats()
    occupant = occupied_map.get(clean_seat)
    if occupant is None:
        return None, []
    return occupant, suggest_nearby_seats(clean_seat, occupied_map, count=2)


@transaction.atomic
def check_in_reader(
    *,
    checked_in_by,
    member=None,
    visitor_name="",
    visitor_phone="",
    visitor_id_type="",
    visitor_id_number="",
    seat_no="",
    pass_type=ReadingSession.PassType.DAY,
    payment_mode=Payment.Mode.CASH,
    notes="",
    ip_address="",
):
    """Check in a Member (free) or a walk-in Day/Hourly Reader."""
    now = timezone.now()
    fee_amount = Decimal("0.00")
    payment = None
    clean_seat = (seat_no or "").strip().upper()

    if clean_seat:
        occupied_map = get_occupied_seats()
        occupant = occupied_map.get(clean_seat)
        if occupant is not None:
            who = occupant.member.full_name if occupant.member else occupant.visitor_name
            suggestions = suggest_nearby_seats(clean_seat, occupied_map, count=2)
            raise SeatOccupiedError(clean_seat, who, suggestions)

    if member is not None:
        if member.status != Member.Status.ACTIVE:
            raise ReadingRoomError(f"Member {member.member_no} is not Active.")
        pass_type = ReadingSession.PassType.MEMBER_FREE
    else:
        if not (visitor_name.strip() and visitor_phone.strip()):
            raise ReadingRoomError("Walk-in visitors require name and phone number.")
        day_fee = core_services.get_setting("reading_day_fee", default=Decimal("50"))
        if pass_type == ReadingSession.PassType.DAY:
            fee_amount = day_fee
            payment = Payment.objects.create(
                member=None,
                purpose=Payment.Purpose.READING_FEE,
                amount=fee_amount,
                mode=payment_mode,
                status=Payment.Status.SUCCESS,
                receipt_no=payment_services.generate_receipt_no(now.date()),
                received_by=checked_in_by,
                paid_at=now,
                notes=f"Day pass for {visitor_name.strip()}",
            )

    session = ReadingSession.objects.create(
        member=member,
        visitor_name=visitor_name.strip(),
        visitor_phone=visitor_phone.strip(),
        visitor_id_type=visitor_id_type.strip(),
        visitor_id_number=member_services.mask_id_number(visitor_id_number),
        seat_no=clean_seat,
        check_in=now,
        checked_in_by=checked_in_by,
        pass_type=pass_type,
        fee_amount=fee_amount,
        payment=payment,
        notes=notes.strip(),
    )

    audit_services.record(
        actor=checked_in_by,
        action="READING_CHECK_IN",
        entity_type="ReadingSession",
        entity_id=session.pk,
        summary=f"Reading room check-in ({pass_type}): {member.member_no if member else visitor_name}",
        ip_address=ip_address,
    )
    return session


@transaction.atomic
def check_out_reader(session, *, actor, payment_mode=Payment.Mode.CASH, ip_address=""):
    """Check out a reader; computes capped hourly fee if pass_type == HOURLY."""
    if session.check_out is not None:
        raise ReadingRoomError("Reader is already checked out.")

    open_copies = session.copies_used.filter(returned_at__isnull=True).count()
    if open_copies > 0:
        raise ReadingRoomError(f"Collect {open_copies} in-library book(s) before check-out.")

    now = timezone.now()
    if session.pass_type == ReadingSession.PassType.HOURLY and session.payment is None:
        day_fee = core_services.get_setting("reading_day_fee", default=Decimal("50"))
        hourly_fee = core_services.get_setting("reading_hourly_fee", default=Decimal("15"))
        hours = max(1, math.ceil((now - session.check_in).total_seconds() / 3600))
        fee = min(day_fee, Decimal(hours) * hourly_fee)
        session.fee_amount = fee
        session.payment = Payment.objects.create(
            member=None,
            purpose=Payment.Purpose.READING_FEE,
            amount=fee,
            mode=payment_mode,
            status=Payment.Status.SUCCESS,
            receipt_no=payment_services.generate_receipt_no(now.date()),
            received_by=actor,
            paid_at=now,
            notes=f"Hourly reading fee ({hours}h, capped at ₹{day_fee})",
        )

    session.check_out = now
    session.save(update_fields=["check_out", "fee_amount", "payment"])

    audit_services.record(
        actor=actor,
        action="READING_CHECK_OUT",
        entity_type="ReadingSession",
        entity_id=session.pk,
        summary=f"Reading room check-out #{session.pk}",
        ip_address=ip_address,
    )
    return session


@transaction.atomic
def issue_in_library_copy(session, *, copy, actor=None, ip_address=""):
    """Log a copy being read inside the reading room (max 2 active books per reader)."""
    from apps.inventory.models import BookCopy

    session = ReadingSession.objects.select_for_update().get(pk=session.pk)
    copy = BookCopy.objects.select_for_update().select_related("book").get(pk=copy.pk)

    if session.check_out is not None:
        raise ReadingRoomError("Session is already closed.")

    max_books = core_services.get_setting("reading_room_max_books", default=2)
    active_count = session.copies_used.filter(returned_at__isnull=True).count()
    if active_count >= max_books:
        raise ReadingRoomError(
            f"Reader already holds {max_books} in-library books. Return at least one before taking another."
        )

    if copy.status != BookCopy.Status.AVAILABLE:
        raise ReadingRoomError(f"Copy {copy.barcode} is not available ({copy.get_status_display()}).")
    if ReadingSessionCopy.objects.filter(copy=copy, returned_at__isnull=True).exists():
        raise ReadingRoomError(f"Copy {copy.barcode} is currently in use by another reading-room visitor.")

    usage = ReadingSessionCopy.objects.create(
        session=session,
        copy=copy,
        condition_at_take=copy.condition,
    )
    if actor is not None:
        audit_services.record(
            actor=actor,
            action="READING_COPY_TAKEN",
            entity_type="ReadingSessionCopy",
            entity_id=usage.pk,
            summary=f"Reading Session #{session.pk} took {copy.barcode} ({copy.condition})",
            ip_address=ip_address,
        )
    return usage


@transaction.atomic
def return_in_library_copy(
    session_copy,
    *,
    condition_at_return=None,
    return_notes="",
    actor=None,
    ip_address="",
):
    """Mark an in-library book returned with timestamp and condition check."""
    from apps.inventory.models import BookCopy

    if session_copy.returned_at is not None:
        raise ReadingRoomError("Copy already returned to desk.")

    copy = BookCopy.objects.select_for_update().get(pk=session_copy.copy_id)
    final_condition = condition_at_return or session_copy.condition_at_take

    session_copy.returned_at = timezone.now()
    session_copy.condition_at_return = final_condition
    session_copy.return_notes = (return_notes or "").strip()
    session_copy.save(update_fields=["returned_at", "condition_at_return", "return_notes"])

    if final_condition != copy.condition:
        copy.condition = final_condition
        if return_notes:
            copy.condition_notes = return_notes.strip()
        if final_condition == BookCopy.Condition.UNUSABLE:
            copy.status = BookCopy.Status.WITHDRAWN
        elif final_condition == BookCopy.Condition.DAMAGED:
            copy.status = BookCopy.Status.IN_REPAIR
        copy.save(update_fields=["condition", "condition_notes", "status", "updated_at"])

    if actor is not None:
        audit_services.record(
            actor=actor,
            action="READING_COPY_RETURNED",
            entity_type="ReadingSessionCopy",
            entity_id=session_copy.pk,
            summary=f"Reading Session #{session_copy.session_id} returned {copy.barcode} ({final_condition})",
            ip_address=ip_address,
        )
    return session_copy
