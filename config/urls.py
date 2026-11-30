"""URL configuration for the Library Management System."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.core.views import home_view

urlpatterns = [
    path("", home_view, name="home"),
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("core/", include("apps.core.urls")),
    path("audit/", include("apps.audit.urls")),
    path("members/", include("apps.members.urls")),
    path("catalog/", include("apps.catalog.urls")),
    path("inventory/", include("apps.inventory.urls")),
    path("circulation/", include("apps.circulation.urls")),
    path("reservations/", include("apps.reservations.urls")),
    path("fines/", include("apps.fines.urls")),
    path("payments/", include("apps.payments.urls")),
    path("reading-room/", include("apps.reading_room.urls")),
    path("reports/", include("apps.reports.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
