"""Forms for the inventory app."""

from django import forms
from django.utils import timezone


class AddCopiesForm(forms.Form):
    """Add 1 or more physical copies of a book with auto-generated barcodes."""

    quantity = forms.IntegerField(
        min_value=1,
        max_value=50,
        initial=1,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    shelf_location = forms.CharField(
        max_length=50,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    acquired_on = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    source = forms.CharField(
        max_length=100,
        initial="Purchase",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        label="Copy Price (leave blank to use Book price)",
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    custom_barcode = forms.CharField(
        max_length=40,
        required=False,
        label="Custom Barcode (optional, only for 1 copy)",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
