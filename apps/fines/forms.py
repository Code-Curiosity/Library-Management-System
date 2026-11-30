"""Forms for the fines app."""

from django import forms


class FineWaiveForm(forms.Form):
    reason = forms.CharField(
        label="Mandatory waiver reason",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
