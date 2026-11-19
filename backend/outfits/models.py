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
    # Soft-remove: when the user answers "Remove this outfit?" with yes, we keep
    # the row (instead of deleting it) so it can stay hidden for good and so
    # repeated dislikes of the same color combo can be counted.
    removed = models.BooleanField(default=False)
    removed_at = models.DateTimeField(null=True, blank=True)
    # Why the user disliked it (optional free text from the thumbs-down popup).
    dislike_reason = models.TextField(blank=True)
    # Optional socks to wear with this outfit (an item whose category is SOCKS).
    # It's only a note on the saved outfit: socks never change which outfits
    # get generated, so 10 pairs of socks don't make 10 variants.
    socks = models.ForeignKey(
        ClothingItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="worn_as_socks",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def color_combo(self):
        """Order-independent color combo, e.g. "black+blue+white". Used to count
        dislikes per combo. Reads the prefetched items, so no extra queries."""
        colors = {(i.color or "").strip().lower() for i in self.items.all()}
        return "+".join(sorted(c for c in colors if c))

    def __str__(self):
        return f"Outfit #{self.pk} for {self.owner}"


class WearLog(models.Model):
    """One row = "I wore this outfit on this day"."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wear_logs",
    )
    outfit = models.ForeignKey(Outfit, on_delete=models.CASCADE, related_name="wear_logs")
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        constraints = [
            # Same outfit on several different days is fine, but not twice on one day.
            models.UniqueConstraint(fields=["outfit", "date"], name="one_wear_log_per_outfit_per_day"),
        ]

    def __str__(self):
        return f"{self.outfit_id} worn {self.date}"

class Collection(models.Model):
    """A trip: a name, how many days, and the saved outfits you plan to wear."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="collections"
    )
    name = models.CharField(max_length=100)
    days = models.PositiveSmallIntegerField(default=1)
    outfits = models.ManyToManyField(Outfit, related_name="collections", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.days} days)"