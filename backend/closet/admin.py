from django.contrib import admin
from .models import ClothingItem


@admin.register(ClothingItem)
class ClothingItemAdmin(admin.ModelAdmin):
    list_display = ("id", "owner", "category", "color", "brand", "created_at")
    list_filter = ("category", "brand")
    search_fields = ("color", "brand", "pattern", "notes")
    readonly_fields = ("created_at",)