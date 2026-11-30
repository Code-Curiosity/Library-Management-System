"""URL routing for the catalog app."""

from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.book_list_view, name="book_list"),
    path("new/", views.book_create_view, name="book_create"),
    path("<int:pk>/", views.book_detail_view, name="book_detail"),
    path("<int:pk>/edit/", views.book_edit_view, name="book_edit"),
    path("authors/new/", views.author_create_view, name="author_create"),
    path("categories/new/", views.category_create_view, name="category_create"),
]
