"""Nightly jobs command: expire memberships/holds, auto-lost loans, and send reminders."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.circulation.models import Loan
from apps.circulation.services import mark_loan_lost
from apps.core import services as core_services
from apps.fines import services as fine_services
from apps.members.models import Member
from apps.notifications import services as notification_services
from apps.reservations import services as reservation_services


class Command(BaseCommand):
    help = "Run daily library maintenance: expire memberships & holds, auto-lost, reminders."

    def handle(self, *args, **options):
        today = timezone.localdate()

        # 1. Mark expired memberships
        expired_members = Member.objects.filter(
            status=Member.Status.ACTIVE, valid_until__lt=today
        ).update(status=Member.Status.EXPIRED)

        # 2. Expire ready holds past pickup deadline
        expired_holds = reservation_services.expire_ready_holds(as_of_date=today)

        # 3. Auto-mark severely overdue loans as LOST
        auto_lost_count = 0
        for loan in Loan.objects.filter(
            status=Loan.Status.OPEN, rule_auto_lost_after_days__isnull=False
        ).select_related("copy", "member"):
            cutoff = loan.due_date + timedelta(days=loan.rule_auto_lost_after_days)
            if today > cutoff:
                mark_loan_lost(loan, actor=None)
                auto_lost_count += 1

        # 4. Due-soon reminders
        due_soon_days = core_services.get_setting("due_soon_days", default=2)
        target_due = today + timedelta(days=due_soon_days)
        sent_due_soon = 0
        for loan in Loan.objects.filter(
            status=Loan.Status.OPEN, due_date=target_due
        ).select_related("member", "book"):
            if loan.member.email:
                log = notification_services.send_notification(
                    member=loan.member,
                    template_code="DUE_SOON",
                    to_address=loan.member.email,
                    related_loan=loan,
                    context={
                        "member_name": loan.member.full_name,
                        "book_title": loan.book.title,
                        "due_date": str(loan.due_date),
                    },
                    dedupe_key=f"DUE_SOON-loan{loan.pk}-{loan.due_date}",
                )
                if log:
                    sent_due_soon += 1

        # 5. Overdue notices
        sent_overdue = 0
        for loan in Loan.objects.filter(
            status=Loan.Status.OPEN, due_date__lt=today
        ).select_related("member", "book"):
            if loan.member.email:
                accruing = fine_services.get_accruing_fine_for_loan(loan, as_of_date=today)
                log = notification_services.send_notification(
                    member=loan.member,
                    template_code="OVERDUE",
                    to_address=loan.member.email,
                    related_loan=loan,
                    context={
                        "member_name": loan.member.full_name,
                        "book_title": loan.book.title,
                        "due_date": str(loan.due_date),
                        "fine_amount": str(accruing),
                    },
                    dedupe_key=f"OVERDUE-loan{loan.pk}-{today}",
                )
                if log:
                    sent_overdue += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Nightly jobs done: expired_members={expired_members}, "
                f"expired_holds={expired_holds}, auto_lost={auto_lost_count}, "
                f"due_soon={sent_due_soon}, overdue={sent_overdue}"
            )
        )
