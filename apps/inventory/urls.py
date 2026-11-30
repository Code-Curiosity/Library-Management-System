"""URL routing for the inventory app."""

from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    path("copies/", views.copy_list_view, name="copy_list"),
    path("copies/picker/", views.copy_picker_view, name="copy_picker"),
    path("book/<int:book_pk>/add-copies/", views.add_copies_view, name="add_copies"),
    path("book/<int:book_pk>/labels/", views.print_labels_view, name="print_labels"),
]
