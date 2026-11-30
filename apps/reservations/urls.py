"""URL routing for the reservations app."""

from django.urls import path

from . import views

app_name = "reservations"

urlpatterns = [
    path("", views.reservation_list_view, name="reservation_list"),
    path("book/<int:book_pk>/place/", views.place_reservation_view, name="place"),
    path("<int:pk>/cancel/", views.cancel_reservation_view, name="cancel"),
]
