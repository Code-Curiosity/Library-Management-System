"""
URL configuration for the Library Management System.

Each app has its own urls.py; they are included here.
"""
from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    # path("members/", include("apps.members.urls")),
    # path("catalog/", include("apps.catalog.urls")),
    # path("inventory/", include("apps.inventory.urls")),
    # path("circulation/", include("apps.circulation.urls")),
    # path("reservations/", include("apps.reservations.urls")),
    # path("fines/", include("apps.fines.urls")),
    # path("payments/", include("apps.payments.urls")),
    # path("reading-room/", include("apps.reading_room.urls")),
    # path("reports/", include("apps.reports.urls")),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
