"""Thin views for circulation: issue, return, renew, lost, and loan rules."""

from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip
from apps.fines import services as fine_services
from apps.inventory.models import BookCopy
from apps.members.models import Member

from . import permissions, services
from .forms import IssueBookForm, LoanRuleForm, ReturnBookForm
from .models import Loan, LoanRule


def _resolve_member(raw_value):
    """Resolve a member by full card number (case-insensitive) or numeric shorthand like '1'."""
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return None
    member = Member.objects.filter(member_no__iexact=cleaned).first()
    if member is not None:
        return member
    if cleaned.isdigit():
        return Member.objects.filter(member_no__iexact=f"MEM-{int(cleaned):04d}").first()
    if cleaned.upper().startswith("MEM-") and cleaned[4:].isdigit():
        return Member.objects.filter(member_no__iexact=f"MEM-{int(cleaned[4:]):04d}").first()
    return None


def _resolve_copy(raw_value):
    """Resolve a copy by barcode (case-insensitive) or numeric shorthand like '10'."""
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return None
    copy = BookCopy.objects.filter(barcode__iexact=cleaned).first()
    if copy is not None:
        return copy
    if cleaned.isdigit():
        return BookCopy.objects.filter(barcode__iexact=f"LIB-{int(cleaned):06d}").first()
    if cleaned.upper().startswith("LIB-") and cleaned[4:].isdigit():
        return BookCopy.objects.filter(barcode__iexact=f"LIB-{int(cleaned[4:]):06d}").first()
    return None


@require_permission_check(permissions.can_issue_book)
def issue_view(request):
    """Desk screen: scan member card and copy barcode to issue a loan."""
    initial = {
        "member_no": request.GET.get("member_no", ""),
        "barcode": request.GET.get("barcode", ""),
    }
    form = IssueBookForm(request.POST or None, initial=initial)
    issued_loan = None
    if request.method == "POST" and form.is_valid():
        member = _resolve_member(form.cleaned_data["member_no"])
        copy = _resolve_copy(form.cleaned_data["barcode"])
        if member is None:
            form.add_error("member_no", "Member number not found.")
        elif copy is None:
            form.add_error("barcode", "Copy barcode not found.")
        else:
            try:
                issued_loan = services.issue_book(
                    member=member,
                    copy=copy,
                    issued_by=request.user,
                    ip_address=get_client_ip(request),
                )
                messages.success(
                    request,
                    f"Issued '{copy.book.title}' ({copy.barcode}) to {member.full_name}. Due: {issued_loan.due_date}",
                )
                form = IssueBookForm()
            except services.IssueBlocked as exc:
                form.add_error(None, str(exc))

    return render(
        request,
        "circulation/issue.html",
        {"form": form, "issued_loan": issued_loan},
    )


@require_permission_check(permissions.can_return_book)
def return_view(request):
    """Desk screen: scan copy barcode on return and collect/record any fine."""
    initial = {"barcode": request.GET.get("barcode", "")}
    form = ReturnBookForm(request.POST or None, initial=initial)
    result = None
    if request.method == "POST" and form.is_valid():
        copy = BookCopy.objects.filter(barcode=form.cleaned_data["barcode"].strip()).first()
        if copy is None:
            form.add_error("barcode", "Copy barcode not found.")
        else:
            try:
                result = services.return_book(
                    copy=copy,
                    received_by=request.user,
                    is_worse=form.cleaned_data["is_worse"],
                    new_condition=form.cleaned_data["new_condition"] or None,
                    damage_severity=form.cleaned_data["damage_severity"] or "MINOR",
                    damage_description=form.cleaned_data["damage_description"],
                    damage_charge=form.cleaned_data["damage_charge"] or Decimal("0.00"),
                    return_notes=form.cleaned_data["return_notes"],
                    ip_address=get_client_ip(request),
                )
                messages.success(request, f"Returned {copy.barcode}.")
                form = ReturnBookForm()
            except services.CirculationError as exc:
                form.add_error(None, str(exc))

    return render(request, "circulation/return.html", {"form": form, "result": result})


@require_permission_check(permissions.can_issue_book)
def loan_list_view(request):
    """List open and recent loans with live accruing fine preview."""
    status_filter = request.GET.get("status", "OPEN")
    loans = Loan.objects.select_related("member", "copy", "book")
    if status_filter in ("OPEN", "RETURNED", "LOST"):
        loans = loans.filter(status=status_filter)
    loan_list = list(loans[:100])
    for loan in loan_list:
        loan.accruing_fine = fine_services.get_accruing_fine_for_loan(loan)
    return render(
        request,
        "circulation/loan_list.html",
        {"loans": loan_list, "status_filter": status_filter},
    )


@require_POST
@login_required
def renew_view(request, pk):
    """Allow staff with renew permission OR the borrowing member to renew an open loan."""
    loan = get_object_or_404(Loan.objects.select_related("member"), pk=pk)
    is_own_member = getattr(request.user, "member", None) == loan.member
    if not (permissions.can_renew_book(request.user) or is_own_member):
        raise PermissionDenied("You cannot renew this loan.")

    try:
        services.renew_loan(loan, acting_user=request.user, ip_address=get_client_ip(request))
        messages.success(request, f"Renewed until {loan.due_date}.")
    except services.CirculationError as exc:
        messages.error(request, str(exc))

    return redirect("members:portal" if is_own_member and not request.user.is_library_staff else "circulation:loan_list")


@require_POST
@require_permission_check(permissions.can_return_book)
def mark_lost_view(request, pk):
    loan = get_object_or_404(Loan, pk=pk)
    try:
        fine = services.mark_loan_lost(loan, actor=request.user, ip_address=get_client_ip(request))
        messages.warning(request, f"Marked lost. Charged ₹{fine.amount}.")
    except services.CirculationError as exc:
        messages.error(request, str(exc))
    return redirect("circulation:loan_list")


@require_permission_check(permissions.can_manage_loan_rules)
def loan_rule_list_view(request):
    services.ensure_default_loan_rules()
    rules = LoanRule.objects.all()
    return render(request, "circulation/rule_list.html", {"rules": rules})


@require_permission_check(permissions.can_manage_loan_rules)
def loan_rule_edit_view(request, pk):
    rule = get_object_or_404(LoanRule, pk=pk)
    form = LoanRuleForm(request.POST or None, instance=rule)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Updated rule: {rule}.")
        return redirect("circulation:rule_list")
    return render(request, "circulation/rule_edit.html", {"rule": rule, "form": form})
