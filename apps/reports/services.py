"""Business rules for reports: live dashboard metrics and CSV datasets."""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from apps.catalog.models import Book
from apps.circulation.models import Loan
from apps.fines.models import Fine
from apps.inventory.models import BookCopy
from apps.members.models import Member
from apps.payments.models import Payment
from apps.reading_room.models import ReadingSession


def local_day_bounds(target_date=None):
    """Return timezone-aware (start, end) datetimes for a local calendar day."""
    day = target_date or timezone.localdate()
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, time.min), tz)
    end = start + timedelta(days=1)
    return day, start, end


def get_dashboard_metrics():
    """Return live dashboard counters for staff."""
    today, day_start, day_end = local_day_bounds()

    issued_today = Loan.objects.filter(issued_at__gte=day_start, issued_at__lt=day_end).count()
    due_today = Loan.objects.filter(status=Loan.Status.OPEN, due_date=today).count()
    overdue_count = Loan.objects.filter(status=Loan.Status.OPEN, due_date__lt=today).count()
    pending_fines = (
        Fine.objects.filter(status=Fine.Status.PENDING).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    today_payments = Payment.objects.filter(
        status=Payment.Status.SUCCESS,
        paid_at__gte=day_start,
        paid_at__lt=day_end,
    )
    cash_today = (
        today_payments.exclude(mode=Payment.Mode.ONLINE)
        .exclude(purpose=Payment.Purpose.DEPOSIT_REFUND)
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )
    online_today = (
        today_payments.filter(mode=Payment.Mode.ONLINE).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )
    reading_room_today = ReadingSession.objects.filter(
        check_in__gte=day_start, check_in__lt=day_end
    ).count()
    active_reading_visitors = ReadingSession.objects.filter(check_out__isnull=True).count()
    active_members_count = Member.objects.filter(status=Member.Status.ACTIVE).count()

    return {
        "issued_today": issued_today,
        "due_today": due_today,
        "overdue_count": overdue_count,
        "pending_fines": pending_fines,
        "cash_today": cash_today,
        "online_today": online_today,
        "reading_room_today": reading_room_today,
        "active_reading_visitors": active_reading_visitors,
        "active_members_count": active_members_count,
    }


def get_overdue_loans():
    today = timezone.localdate()
    return (
        Loan.objects.filter(status=Loan.Status.OPEN, due_date__lt=today)
        .select_related("member", "copy", "book")
        .order_by("due_date")
    )


def get_popular_books(limit=20):
    return (
        Book.objects.annotate(loan_count=Count("loans"))
        .select_related("category")
        .order_by("-loan_count", "title")[:limit]
    )


def get_inventory_summary():
    return (
        BookCopy.objects.filter(is_active=True)
        .values("status")
        .annotate(count=Count("id"))
        .order_by("status")
    )


def get_member_summary():
    return (
        Member.objects.values("member_type", "status")
        .annotate(count=Count("id"))
        .order_by("member_type", "status")
    )


def get_daily_cash_summary(target_date=None):
    _, day_start, day_end = local_day_bounds(target_date)
    return (
        Payment.objects.filter(
            status=Payment.Status.SUCCESS,
            paid_at__gte=day_start,
            paid_at__lt=day_end,
        )
        .values("received_by__email", "mode", "purpose")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("mode", "purpose")
    )
