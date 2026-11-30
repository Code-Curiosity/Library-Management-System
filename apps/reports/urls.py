"""URL routing for the reports app."""

from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.reports_home_view, name="reports_home"),
    path("export/<str:report_name>/", views.export_csv_view, name="export_csv"),
]
