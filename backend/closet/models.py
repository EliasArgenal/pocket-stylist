from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils import timezone

class ActiveClothingItemManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)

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
    
    class itemType(models.TextChoices):
        TEE = "TEE", "Tee"
        LONG_SLEEVE = "LONG_SLEEVE", "Long-sleeve tee"
        BUTTON_DOWN = "BUTTON_DOWN", "Button down"
        BLOUSE = "BLOUSE", "Blouse"
        POLO = "POLO", "Polo"
        TANK = "TANK", "Tank"
        SWEATER = "SWEATER", "Sweater"
        HOODIE = "HOODIE", "Hoodie"
        ATHLETIC_SHIRT = "ATHLETIC_SHIRT", "Atheltic shirt"

        #BOTTOMS
        JEANS = "JEANS", "Jeans"
        TROUSERS = "TROUSERS", "Trousers"
        CHINOS = "CHINOS", "Chinos"
        SHORTS = "SHORTS", "Shorts"
        ATHLETIC_SHORTS = "ATHLETIC_SHORTS", "Athletic Shorts"
        LEGGINGS = "LEGGINGS", "Leggings"
        SKIRT = "SKIRT", "Skirt"
        JOGGERS = "JOGGERS", "Joggers"

        #SHOES
        SNEAKERS = "SNEAKERS", "Sneakers"
        DRESS_SHOES = "DRESS_SHOES", "Dress shoes"
        BOOTS = "BOOTS", "Boots"
        SANDALS = "SANDALS", "Sandals"
        LOAFERS = "LOAFERS", "Loafers"

        #OUTERWEAR
        JACKET = "JACKET", "Jacket"
        PUFFER = "PUFFER", "Puffer"
        BLAZER = "BLAZER", "Blazer"
        COAT = "COAT", "Coat"
        CARDIGAN = "CARDIGAN", "Cardigan"

        #SOCKS
        SOCKS = "SOCKS", "Socks"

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
    item_type = models.CharField(
        max_length=50,
        choices=itemType.choices,
        blank=True,
        default="",
        help_text="Specific sub-category like hoodie or Jeans"
    )
    
    is_demo = models.BooleanField(default=False)
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)


    objects = ActiveClothingItemManager()  
    all_objects = models.Manager() 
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
class TagEdit(models.Model):
    class Field(models.TextChoices):
        CATEGORY = "CATEGORY", "Category"
        TYPE = "TYPE", "Type"
        COLOR = "COLOR", "Color"
        PATTERN = "PATTERN", "Pattern"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tag_edits"
    )
    item = models.ForeignKey(
        "ClothingItem",
        on_delete=models.CASCADE,
        related_name="tag_edits"
    )
    field = models.CharField(max_length=20, choices=Field.choices)
    old_value = models.CharField(max_length=100, blank=True)
    new_value = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
    
    def __str__(self):
        return f"{self.field}: {self.old_value} ->  {self.new_value}"

        