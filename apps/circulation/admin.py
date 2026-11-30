from django.contrib import admin
from .models import Loan, LoanRenewal, LoanRule

admin.site.register(LoanRule)
admin.site.register(Loan)
admin.site.register(LoanRenewal)
