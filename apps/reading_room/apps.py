from django.apps import AppConfig


class ReadingRoomConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.reading_room"
    label = "reading_room"
    verbose_name = "Reading room check-in/out, walk-in visitors"
