from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

class ClothingItem(models.Model):
    class Category(models.TextChoices):
        TOP = "TOP", "Top"
        BOTTOM = "BOTTOM", "Bottom"
        SHOES = "SHOES", "Shoes"
        OUTERWEAR = "OUTERWEAR", "Outerwear"
        ACCESSORY = "ACCESSORY", "Accessory"
        SOCKS = "SOCKS", "Socks"

    class Occasion(models.TextChoices):
        CASUAL = "CASUAL", "Casual"
        FORMAL = "FORMAL", "Formal"
        ATHLETIC = "ATHLETIC", "Athletic"

    class WeatherBand(models.TextChoices):
        HOT = "HOT", "Hot"
        MILD = "MILD", "Mild"
        COLD = "COLD", "Cold"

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
        blank=False,
        null=False,
    )
    quantity = models.PositiveIntegerField(default=1)
    color = models.CharField(max_length=50, blank=True)
    pattern = models.CharField(max_length=50, blank=True)
    brand = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    # An item can fit more than one occasion (e.g. a plain tee is both
    # CASUAL and ATHLETIC), so these are arrays rather than a single choice.
    # Blank list = not tagged yet; matching.py treats that as "fits anything"
    # on that axis rather than excluding the item. Auto-filled by
    # tagging.py's CLIP pipeline, same as color/pattern; retag_items backfills
    # items tagged before these fields existed.
    occasions = ArrayField(
        models.CharField(max_length=10, choices=Occasion.choices),
        default=list,
        blank=True,
    )
    weather_bands = ArrayField(
        models.CharField(max_length=10, choices=WeatherBand.choices),
        default=list,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_category_display()} – {self.color} ({self.owner})"

    def save(self, *args, **kwargs):
        if self.color:
            self.color = self.color.strip().lower()
        if self.pattern:
            self.pattern = self.pattern.strip().lower()
        if self.brand:
            self.brand = self.brand.strip()
        if self.notes:
            self.notes = self.notes.strip()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        for field_name in ("image", "processed_image"):
            f = getattr(self, field_name)
            if f:
                f.storage.delete(f.name)
        super().delete(*args, **kwargs)
