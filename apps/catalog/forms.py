"""Forms for the catalog app."""

from django import forms

from .models import Author, Category, ItemType


class BookForm(forms.Form):
    """Add or edit a Book title."""

    title = forms.CharField(max_length=300, widget=forms.TextInput(attrs={"class": "form-control"}))
    subtitle = forms.CharField(
        max_length=300, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    isbn = forms.CharField(
        max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    authors = forms.ModelMultipleChoiceField(
        queryset=Author.objects.order_by("name"),
        widget=forms.SelectMultiple(attrs={"class": "form-select", "size": "4"}),
    )
    category = forms.ModelChoiceField(
        queryset=Category.objects.order_by("name"),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    item_type = forms.ChoiceField(
        choices=ItemType.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    publisher = forms.CharField(
        max_length=200, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    edition = forms.CharField(
        max_length=50, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    language = forms.CharField(
        max_length=50, initial="English", widget=forms.TextInput(attrs={"class": "form-control"})
    )
    publication_year = forms.IntegerField(
        required=False, widget=forms.NumberInput(attrs={"class": "form-control"})
    )
    description = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 2})
    )


class AuthorForm(forms.Form):
    name = forms.CharField(max_length=200, widget=forms.TextInput(attrs={"class": "form-control"}))


class CategoryForm(forms.Form):
    name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={"class": "form-control"}))
    description = forms.CharField(
        max_length=255, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
