from django.conf import settings
from django.db import models

class ClothingItem(models.Model):
    class Category(models.TextChoices):
        TOP = "TOP", "Top"
        BOTTOM = "BOTTOM", "Bottom"
        SHOES = "SHOES", "Shoes"
        OUTERWEAR = "OUTERWEAR", "Outerwear"
        ACCESSORY = "ACCESSORY", "Accessory"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="clothing_items",
    )
    image = models.ImageField(upload_to="clothing/originals/%Y/%m/")
    processed_image = models.ImageField(
        upload_to="clothing/processed/%Y/%m/",
        blank=True,
        null=True,
    )
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        # writable / manual for now → no default, or a sensible default
        blank=False,
        null=False,
    )
    color = models.CharField(max_length=50)
    pattern = models.CharField(max_length=50, blank=True)
    brand = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_category_display()} – {self.color} ({self.owner})"
