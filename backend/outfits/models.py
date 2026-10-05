from django.conf import settings
from django.db import models

from closet.models import ClothingItem


class Outfit(models.Model):
    class Occasion(models.TextChoices):
        CASUAL = "CASUAL", "Casual"
        WORK = "WORK", "Work"
        FORMAL = "FORMAL", "Formal"

    class Rating(models.TextChoices):
        UP = "UP", "Thumbs up"
        DOWN = "DOWN", "Thumbs down"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="outfits",
    )
    items = models.ManyToManyField(
        ClothingItem,
        related_name="outfits",
    )
    # Optional user-given label (e.g. "Dinner with the in-laws"). Blank means
    # unnamed -- the frontend shows its own fallback label in that case.
    name = models.CharField(max_length=100, blank=True)
    occasion = models.CharField(
        max_length=10,
        choices=Occasion.choices,
        blank=True,  # not every outfit needs a specific occasion attached
    )
    # Plain text for now (e.g. "58F, light rain") — weather-aware reasoning
    # is a later sprint, this just records whatever context was used.
    weather_context = models.CharField(max_length=100, blank=True)
    rating = models.CharField(
        max_length=4,
        choices=Rating.choices,
        blank=True,  # empty until the user actually reacts to the outfit
    )
    feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Outfit #{self.pk} for {self.owner}"