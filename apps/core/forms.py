"""Forms for the core app."""

from django import forms


class SettingEditForm(forms.Form):
    """Edit the value of one library setting."""

    value = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
