"""
Outfit matching logic.

Sprint 1: naive version - no compatibility scoring yet. Groups the user's
ClothingItems by category and generates every valid combination of one
TOP + one BOTTOM + one SHOES, with OUTERWEAR optional.
"""

import itertools

from closet.models import ClothingItem
from .colors import outfit_colors_ok


def suggest_outfits(user, occasion=None, limit=5):
    """
    Return up to `limit` candidate outfits for `user`. Each outfit is a
    list of ClothingItem instances (one TOP, one BOTTOM, one SHOES, and
    optionally one OUTERWEAR).
    """
    items = ClothingItem.objects.filter(owner=user)

    tops = list(items.filter(category=ClothingItem.Category.TOP))
    bottoms = list(items.filter(category=ClothingItem.Category.BOTTOM))
    shoes = list(items.filter(category=ClothingItem.Category.SHOES))
    outerwear = list(items.filter(category=ClothingItem.Category.OUTERWEAR))

    if not tops or not bottoms or not shoes:
        return []  # can't build a full outfit without one of each required piece

    outerwear_choices = outerwear + [None]  # None = no jacket, since it's optional

    candidates = []
    for top, bottom, shoe, jacket in itertools.product(tops, bottoms, shoes, outerwear_choices):
        outfit_items = [top, bottom, shoe]
        if jacket is not None:
            outfit_items.append(jacket)

        if not outfit_colors_ok(outfit_items):
            continue  # colors clash, skip this combo

        candidates.append(outfit_items)
        if len(candidates) >= limit:
            return candidates

    return candidates