from django.contrib import admin
from .models import Notification, NotificationTemplate

admin.site.register(NotificationTemplate)
admin.site.register(Notification)
