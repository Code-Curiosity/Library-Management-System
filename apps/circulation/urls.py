"""URL routing for the circulation app."""

from django.urls import path

from . import views

app_name = "circulation"

urlpatterns = [
    path("issue/", views.issue_view, name="issue"),
    path("return/", views.return_view, name="return"),
    path("loans/", views.loan_list_view, name="loan_list"),
    path("loans/<int:pk>/renew/", views.renew_view, name="renew"),
    path("loans/<int:pk>/lost/", views.mark_lost_view, name="mark_lost"),
    path("rules/", views.loan_rule_list_view, name="rule_list"),
    path("rules/<int:pk>/edit/", views.loan_rule_edit_view, name="rule_edit"),
]
