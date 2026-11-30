"""Models for the catalog app: Author, Category, Book (title)."""

from django.db import models


class ItemType(models.TextChoices):
    GENERAL = "GENERAL", "General"
    TEXTBOOK = "TEXTBOOK", "Textbook"
    REFERENCE = "REFERENCE", "Reference"


class Author(models.Model):
    """Managed author list to avoid free-text duplicates."""

    name = models.CharField(max_length=200, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Category(models.Model):
    """Subject category for books."""

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class Book(models.Model):
    """A book title (the work itself, not an individual physical copy)."""

    isbn = models.CharField(max_length=20, unique=True, null=True, blank=True)
    title = models.CharField(max_length=300)
    subtitle = models.CharField(max_length=300, blank=True)
    authors = models.ManyToManyField(Author, related_name="books")
    publisher = models.CharField(max_length=200, blank=True)
    edition = models.CharField(max_length=50, blank=True)
    language = models.CharField(max_length=50, default="English")
    publication_year = models.PositiveIntegerField(null=True, blank=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="books",
    )
    item_type = models.CharField(
        max_length=10,
        choices=ItemType.choices,
        default=ItemType.GENERAL,
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Default replacement price in INR and fine cap.",
    )
    description = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to="catalog/covers/", blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]
        indexes = [models.Index(fields=["title"])]
        permissions = [
            ("manage_catalog", "Can add and edit books, authors, and categories"),
        ]

    def __str__(self):
        return self.title
