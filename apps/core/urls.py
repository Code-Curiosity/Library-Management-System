"""URL routing for the core app."""

from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("settings/", views.setting_list_view, name="setting_list"),
    path("settings/<str:key>/edit/", views.setting_edit_view, name="setting_edit"),
]
