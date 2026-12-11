"""Thin views for reports: summary tables and CSV exports."""

import csv

from django.http import Http404, HttpResponse
from django.shortcuts import render

from apps.accounts.permissions import require_permission_check
from apps.inventory.models import BookCopy
from apps.members.models import Member
from apps.payments.models import Payment

from . import permissions, services


@require_permission_check(permissions.can_view_reports)
def reports_home_view(request):
    return render(
        request,
        "reports/reports_home.html",
        {
            "metrics": services.get_dashboard_metrics(),
            "overdue_loans": services.get_overdue_loans()[:50],
            "popular_books": services.get_popular_books(10),
            "inventory_summary": services.get_inventory_summary(),
            "member_summary": services.get_member_summary(),
            "cash_summary": services.get_daily_cash_summary(),
        },
    )


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value):
    """Neutralize spreadsheet formula-injection characters when exporting CSV cells."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def _write_csv_row(writer, row):
    writer.writerow([_safe_csv_cell(cell) for cell in row])


@require_permission_check(permissions.can_view_reports)
def export_csv_view(request, report_name):
    """Stream CSV downloads for overdue, collections, members, or inventory."""
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{report_name}.csv"'
    writer = csv.writer(response)

    if report_name == "overdue":
        _write_csv_row(writer, ["Loan ID", "Member No", "Member Name", "Barcode", "Title", "Due Date"])
        for loan in services.get_overdue_loans().iterator(chunk_size=500):
            _write_csv_row(writer, [
                loan.pk,
                loan.member.member_no,
                loan.member.full_name,
                loan.copy.barcode,
                loan.book.title,
                loan.due_date,
            ])
    elif report_name == "collections":
        _write_csv_row(writer, ["Receipt No", "Paid At", "Member No", "Purpose", "Mode", "Amount", "Received By"])
        qs = Payment.objects.filter(status=Payment.Status.SUCCESS).select_related("member", "received_by")
        for p in qs.iterator(chunk_size=500):
            _write_csv_row(writer, [
                p.receipt_no,
                p.paid_at,
                p.member.member_no if p.member else "Walk-in",
                p.purpose,
                p.mode,
                p.amount,
                p.received_by.email if p.received_by else "Online",
            ])
    elif report_name == "members":
        _write_csv_row(writer, ["Member No", "Type", "Name", "Phone", "Status", "Valid Until", "Deposit Held"])
        for m in Member.objects.iterator(chunk_size=500):
            _write_csv_row(writer, [
                m.member_no,
                m.member_type,
                m.full_name,
                m.phone,
                m.status,
                m.valid_until or "No expiry",
                m.deposit_paid,
            ])
    elif report_name == "inventory":
        _write_csv_row(writer, ["Barcode", "Title", "Item Type", "Shelf", "Status", "Condition"])
        qs = BookCopy.objects.select_related("book").filter(is_active=True)
        for c in qs.iterator(chunk_size=500):
            _write_csv_row(writer, [
                c.barcode,
                c.book.title,
                c.book.item_type,
                c.shelf_location,
                c.status,
                c.condition,
            ])
    else:
        raise Http404("Unknown report")

    return response
