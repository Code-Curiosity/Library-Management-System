"""Thin views for fines: list and waive."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip

from . import permissions, services
from .forms import FineWaiveForm
from .models import Fine


@require_permission_check(permissions.can_view_fines)
def fine_list_view(request):
    status = request.GET.get("status", "PENDING")
    fines = Fine.objects.select_related("member", "loan")
    if status in ("PENDING", "PAID", "WAIVED"):
        fines = fines.filter(status=status)
    return render(
        request,
        "fines/fine_list.html",
        {"fines": fines[:100], "status_filter": status},
    )


@require_permission_check(permissions.can_waive_fine)
def fine_waive_view(request, pk):
    fine = get_object_or_404(Fine.objects.select_related("member"), pk=pk)
    form = FineWaiveForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.waive_fine(
                fine,
                actor=request.user,
                reason=form.cleaned_data["reason"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, f"Waived fine #{fine.pk}.")
            return redirect("fines:fine_list")
        except services.FineError as exc:
            form.add_error(None, str(exc))
    return render(request, "fines/fine_waive.html", {"fine": fine, "form": form})
