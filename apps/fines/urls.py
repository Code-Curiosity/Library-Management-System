"""URL routing for the fines app."""

from django.urls import path

from . import views

app_name = "fines"

urlpatterns = [
    path("", views.fine_list_view, name="fine_list"),
    path("<int:pk>/waive/", views.fine_waive_view, name="fine_waive"),
]
