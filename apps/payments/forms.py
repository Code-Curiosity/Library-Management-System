"""Forms for the payments app."""

from django import forms

from .models import Payment


class DeskCollectForm(forms.Form):
    mode = forms.ChoiceField(
        choices=[
            (Payment.Mode.CASH, "Cash"),
            (Payment.Mode.UPI_COUNTER, "UPI at Counter"),
            (Payment.Mode.CARD_MACHINE, "Card Machine"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )


class ManualUPIForm(forms.Form):
    reference = forms.CharField(
        max_length=60,
        label="UPI Reference / UTR Number",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
