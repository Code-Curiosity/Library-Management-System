"""Core views: homepage dashboard and library-wide settings management."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from apps.accounts.permissions import require_permission_check
from apps.audit.services import get_client_ip
from apps.reports import services as report_services

from . import permissions, services
from .forms import SettingEditForm
from .models import Setting


@never_cache
def home_view(request):
    """Render staff live dashboard, member portal link, or public welcome."""
    context = {}
    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.is_library_staff:
            context["metrics"] = report_services.get_dashboard_metrics()
        elif request.user.is_member:
            return redirect("members:portal")
    return render(request, "home.html", context)


@require_permission_check(permissions.can_manage_settings)
def setting_list_view(request):
    """Show all library-wide settings (seeding defaults if missing)."""
    services.ensure_default_settings()
    settings_list = Setting.objects.select_related("updated_by").all()
    return render(request, "core/setting_list.html", {"settings_list": settings_list})


@require_permission_check(permissions.can_manage_settings)
def setting_edit_view(request, key):
    """Edit one library-wide setting."""
    services.ensure_default_settings()
    setting = get_object_or_404(Setting, key=key)
    form = SettingEditForm(request.POST or None, initial={"value": setting.value})

    if request.method == "POST" and form.is_valid():
        try:
            services.update_setting(
                key=setting.key,
                new_value=form.cleaned_data["value"],
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.success(request, f"Updated '{setting.key}'.")
            return redirect("core:setting_list")
        except services.SettingError as exc:
            form.add_error("value", str(exc))

    return render(
        request,
        "core/setting_edit.html",
        {"setting": setting, "form": form},
    )
