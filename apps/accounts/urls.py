"""URL routing for the accounts app."""

from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("password/change/", views.change_password_view, name="change_password"),
    path("password/reset/", views.password_reset_request_view, name="password_reset"),
    path(
        "password/set/<uidb64>/<token>/",
        views.set_password_confirm_view,
        name="set_password_confirm",
    ),
    path("staff/", views.staff_list_view, name="staff_list"),
    path("staff/new/", views.staff_create_view, name="staff_create"),
    path("staff/<int:pk>/edit/", views.staff_edit_view, name="staff_edit"),
    path("staff/<int:pk>/toggle/", views.staff_toggle_active_view, name="staff_toggle"),
    path(
        "staff/<int:pk>/reset-password/",
        views.staff_reset_password_view,
        name="staff_reset_password",
    ),
    path("roles/", views.role_list_view, name="role_list"),
    path("roles/new/", views.role_edit_view, name="role_create"),
    path("roles/<int:pk>/edit/", views.role_edit_view, name="role_edit"),
]
