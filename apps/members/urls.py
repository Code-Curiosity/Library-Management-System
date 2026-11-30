"""URL routing for the members app."""

from django.urls import path

from . import views

app_name = "members"

urlpatterns = [
    path("", views.member_list_view, name="member_list"),
    path("new/", views.member_register_view, name="member_register"),
    path("<int:pk>/", views.member_detail_view, name="member_detail"),
    path("<int:pk>/card/", views.member_card_view, name="member_card"),
    path("<int:pk>/renew/", views.outsider_renew_view, name="outsider_renew"),
    path("<int:pk>/revalidate/", views.student_revalidate_view, name="student_revalidate"),
    path("<int:pk>/suspend/", views.member_toggle_suspend_view, name="member_suspend"),
    path("<int:pk>/close/", views.member_close_view, name="member_close"),
    # Admin fees & caution money policies
    path("policies/", views.policy_list_view, name="policy_list"),
    path("policies/<int:pk>/edit/", views.policy_edit_view, name="policy_edit"),
    # Member self-service portal
    path("portal/", views.member_portal_view, name="portal"),
]
