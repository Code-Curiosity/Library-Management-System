from django.contrib import admin
from .models import Member, MemberTypePolicy

admin.site.register(MemberTypePolicy)
admin.site.register(Member)
