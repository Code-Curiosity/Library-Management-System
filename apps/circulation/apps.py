from django.apps import AppConfig


class CirculationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.circulation"
    label = "circulation"
    verbose_name = "Issue, return, renew loans and loan rules"
