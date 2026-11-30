"""Thin views for members and the member self-service portal."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip, record as audit_record
from apps.circulation.models import Loan
from apps.core import permissions as core_permissions
from apps.fines import services as fine_services
from apps.fines.models import Fine
from apps.payments.models import Payment
from apps.reservations.models import Reservation

from . import permissions, services
from .forms import (
    MemberRegisterForm,
    MemberTypePolicyForm,
    OutsiderRenewForm,
    StudentRevalidateForm,
)
from .models import Member, MemberTypePolicy


@require_permission_check(permissions.can_view_members)
def member_list_view(request):
    """Search and list registered members."""
    q = request.GET.get("q", "").strip()
    members = Member.objects.all()
    if q:
        members = members.filter(
            Q(member_no__icontains=q) | Q(full_name__icontains=q) | Q(phone__icontains=q)
        )
    return render(request, "members/member_list.html", {"members": members[:100], "q": q})


@require_permission_check(permissions.can_manage_members)
def member_register_view(request):
    """Register a Student, Employee, or Outsider Member."""
    services.ensure_default_policies()
    policies_data = {
        p.member_type: {
            "deposit": float(p.deposit_amount),
            "fee_12m": float(p.membership_fee),
            "fee_6m": float(p.membership_fee_6m),
            "max_books": p.max_books_total,
        }
        for p in MemberTypePolicy.objects.all()
    }
    form = MemberRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            data = form.cleaned_data.copy()
            data.pop("confirm_payment", None)
            member, temp_pw = services.register_member(
                **data,
                created_by=request.user,
                request=request,
                ip_address=get_client_ip(request),
            )
            if temp_pw:
                return render(
                    request,
                    "accounts/staff_temp_password.html",
                    {
                        "staff_user": member.user,
                        "temp_password": temp_pw,
                        "back_url": reverse("members:member_detail", args=[member.pk]),
                        "back_label": f"View {member.member_no} Profile",
                    },
                )
            messages.success(request, f"Registered {member.member_no} ({member.full_name}).")
            return redirect("members:member_detail", pk=member.pk)
        except services.MemberError as exc:
            form.add_error(None, str(exc))

    return render(
        request,
        "members/member_register.html",
        {"form": form, "policies_data": policies_data},
    )


@require_permission_check(permissions.can_view_members)
def member_detail_view(request, pk):
    """View member profile, active loans, fines, holds, payments, and actions."""
    member = get_object_or_404(Member, pk=pk)
    loans = Loan.objects.filter(member=member).select_related("copy", "book")[:20]
    fines = Fine.objects.filter(member=member)[:20]
    payments = Payment.objects.filter(member=member).order_by("-created_at")[:20]
    unpaid_total = fine_services.get_member_unpaid_total(member)
    return render(
        request,
        "members/member_detail.html",
        {
            "member": member,
            "loans": loans,
            "fines": fines,
            "payments": payments,
            "unpaid_total": unpaid_total,
        },
    )


@require_permission_check(permissions.can_view_members)
def member_card_view(request, pk):
    """Printable library membership card with member number."""
    member = get_object_or_404(Member, pk=pk)
    return render(request, "members/member_card.html", {"member": member})


@require_permission_check(permissions.can_manage_members)
def outsider_renew_view(request, pk):
    """Renew an Outsider Member's 6-month or 12-month plan."""
    member = get_object_or_404(Member, pk=pk)
    form = OutsiderRenewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.renew_outsider_membership(
                member,
                plan_months=int(form.cleaned_data["plan_months"]),
                payment_mode=form.cleaned_data["payment_mode"],
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.success(request, f"Renewed {member.member_no} until {member.valid_until}.")
            return redirect("members:member_detail", pk=member.pk)
        except services.MemberError as exc:
            form.add_error(None, str(exc))
    return render(request, "members/member_renew.html", {"member": member, "form": form})


@require_permission_check(permissions.can_manage_members)
def student_revalidate_view(request, pk):
    """Extend a Student's validity date for the next academic year."""
    member = get_object_or_404(Member, pk=pk)
    form = StudentRevalidateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.revalidate_student(
                member,
                new_valid_until=form.cleaned_data["new_valid_until"],
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.success(request, f"Student revalidated until {member.valid_until}.")
            return redirect("members:member_detail", pk=member.pk)
        except services.MemberError as exc:
            form.add_error(None, str(exc))
    return render(request, "members/student_revalidate.html", {"member": member, "form": form})


@require_POST
@require_permission_check(permissions.can_manage_members)
def member_toggle_suspend_view(request, pk):
    member = get_object_or_404(Member, pk=pk)
    try:
        services.toggle_suspend_member(member, actor=request.user, ip_address=get_client_ip(request))
        messages.success(request, f"Member status is now {member.get_status_display()}.")
    except services.MemberError as exc:
        messages.error(request, str(exc))
    return redirect("members:member_detail", pk=member.pk)


@require_POST
@require_permission_check(permissions.can_manage_members)
def member_close_view(request, pk):
    member = get_object_or_404(Member, pk=pk)
    try:
        refunded = services.close_member(member, actor=request.user, ip_address=get_client_ip(request))
        messages.success(request, f"Membership closed. Deposit refunded: ₹{refunded}.")
    except services.MemberError as exc:
        messages.error(request, str(exc))
    return redirect("members:member_detail", pk=member.pk)


@login_required
def member_portal_view(request):
    """Self-service portal: members only ever see their OWN loans, holds, fines, receipts."""
    member = getattr(request.user, "member", None)
    if member is None:
        raise PermissionDenied("Your user account is not linked to a Member profile.")

    open_loans = Loan.objects.filter(member=member, status=Loan.Status.OPEN).select_related("copy", "book")
    for loan in open_loans:
        loan.accruing_fine = fine_services.get_accruing_fine_for_loan(loan)

    holds = Reservation.objects.filter(
        member=member, status__in=[Reservation.Status.WAITING, Reservation.Status.READY]
    ).select_related("book", "copy")
    fines = Fine.objects.filter(member=member).order_by("-created_at")
    receipts = Payment.objects.filter(member=member, status=Payment.Status.SUCCESS).order_by("-paid_at")

    return render(
        request,
        "members/portal.html",
        {
            "member": member,
            "open_loans": open_loans,
            "holds": holds,
            "fines": fines,
            "receipts": receipts,
        },
    )



@require_permission_check(core_permissions.can_manage_settings)
def policy_list_view(request):
    """Admin view of membership fees, caution money, and total book limits."""
    services.ensure_default_policies()
    policies = MemberTypePolicy.objects.all()
    return render(request, "members/policy_list.html", {"policies": policies})


@require_permission_check(core_permissions.can_manage_settings)
def policy_edit_view(request, pk):
    """Edit fees, caution money, validity, and overall book cap for one member type."""
    policy = get_object_or_404(MemberTypePolicy, pk=pk)
    form = MemberTypePolicyForm(request.POST or None, instance=policy)
    if request.method == "POST" and form.is_valid():
        form.save()
        audit_record(
            actor=request.user,
            action="POLICY_CHANGED",
            entity_type="MemberTypePolicy",
            entity_id=policy.pk,
            summary=f"Updated {policy.get_member_type_display()} policy (deposit ₹{policy.deposit_amount}, 12m ₹{policy.membership_fee}, 6m ₹{policy.membership_fee_6m})",
            ip_address=get_client_ip(request),
        )
        messages.success(request, f"Updated {policy.get_member_type_display()} policy.")
        return redirect("members:policy_list")
    return render(request, "members/policy_edit.html", {"policy": policy, "form": form})
