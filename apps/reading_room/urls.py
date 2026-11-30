"""URL routing for the reading_room app."""

from django.urls import path

from . import views

app_name = "reading_room"

urlpatterns = [
    path("", views.session_list_view, name="session_list"),
    path("check-in/", views.check_in_view, name="check_in"),
    path("check-seat/", views.check_seat_view, name="check_seat"),
    path("<int:pk>/check-out/", views.check_out_view, name="check_out"),
    path("<int:pk>/receipt/", views.session_receipt_view, name="session_receipt"),
    path("<int:pk>/add-copy/", views.add_reference_copy_view, name="add_copy"),
    path("copy/<int:copy_pk>/return/", views.return_reference_copy_view, name="return_copy"),
]
