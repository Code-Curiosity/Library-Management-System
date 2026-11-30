from django.contrib import admin
from .models import GatewayEvent, Payment

admin.site.register(Payment)
admin.site.register(GatewayEvent)
