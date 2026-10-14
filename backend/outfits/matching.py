"""
Outfit matching logic.

Sprint 1: naive version - groups the user's ClothingItems by category and
generates every valid combination of one TOP + one BOTTOM + one SHOES,
with OUTERWEAR optional.

Sprint 2: added color-compatibility filtering (colors.py), and
occasion/weather context filtering (this file). By default this generates
every color-compatible combo (optionally narrowed by occasion); weather
filtering only kicks in when explicitly asked for (factor_weather=True),
matching the UI: an occasion picker that's always applied, plus a
"Factor in today's weather" on/off toggle.
"""

import itertools
import random

from closet.models import ClothingItem
from .colors import outfit_colors_ok
from .models import Outfit
from .weather import get_current_weather_band


# Upper bound on combos built before ranking, so a huge closet can't blow up
# the product loop. Feedback ranking only reorders within this pool.
MAX_CANDIDATES = 3000


def _item_fits_context(item, occasion, weather_band) -> bool:
    """
    True if `item` works for the requested occasion/weather.

    An item with an empty occasions/weather_bands list hasn't been tagged
    for that axis yet (closet items tagged before these fields existed, or
    not yet retagged -- see closet/management/commands/retag_items.py), so
    it's treated as "fits anything" on that axis rather than excluded.
    Once retagged, it'll actually be filtered like everything else.
    """
    if occasion and item.occasions and occasion not in item.occasions:
        return False
    if weather_band and item.weather_bands and weather_band not in item.weather_bands:
        return False
    return True


def _styles_compatible(outfit_items) -> bool:
    """
    True if every tagged piece shares at least one style (CASUAL / FORMAL /
    ATHLETIC) with the rest, so leggings never end up with dress shoes and a
    blazer. Untagged pieces fit anything and are ignored.
    """
    tagged = [set(item.occasions) for item in outfit_items if item.occasions]
    if len(tagged) < 2:
        return True
    return bool(set.intersection(*tagged))


def _feedback_ranks(user) -> dict:
    """
    Map each exact item combination the user has rated to a sort rank:
    0 = thumbs up (show first), 2 = thumbs down (show last). Combos with no
    rating aren't in the map and get rank 1 (middle) at the call site.

    If the same combo was rated more than once, the most recent rating wins
    (Outfit is ordered newest-first, so the first one seen is the latest).
    """
    ranks = {}
    rated = Outfit.objects.filter(owner=user).exclude(rating="").prefetch_related("items")
    for outfit in rated:
        key = frozenset(item.id for item in outfit.items.all())
        if key in ranks:
            continue
        ranks[key] = 0 if outfit.rating == Outfit.Rating.UP else 2
    return ranks


def suggest_outfits(user, occasion=None, weather_band=None, factor_weather=False, limit=5, seed=None):
    """
    Return up to `limit` candidate outfits for `user` (every valid outfit if
    `limit` is None). Each outfit is a
    list of ClothingItem instances (one TOP, one BOTTOM, one SHOES, and
    optionally one OUTERWEAR).

    `occasion` -- one of ClothingItem.Occasion (CASUAL/FORMAL/ATHLETIC), or
    None to not filter by occasion. Always applied when given.

    `factor_weather` -- the "Factor in today's weather" toggle. False
    (default): weather is ignored entirely, every occasion-matching combo
    is a candidate. True: the live current weather is looked up (see
    weather.py) and items that don't fit it are excluded, same as
    occasion.

    `weather_band` -- explicit override (one of ClothingItem.WeatherBand),
    mainly for testing without depending on the real current temperature.
    Only has an effect when factor_weather=True; if factor_weather=True and
    weather_band isn't given, the live weather is looked up automatically.

    Pieces in one outfit must also share a style (see _styles_compatible).

    Candidates are shuffled so results aren't always built around the first
    top in the closet. Pass the same `seed` to get the same order again
    (used so page 2 continues page 1).

    Thumbs up/down feedback: combos the user has liked are listed first,
    unrated ones next, and disliked ones last (ranked lower, not hidden).
    """
    if not factor_weather:
        weather_band = None
    elif weather_band is None:
        weather_band = get_current_weather_band()
        # get_current_weather_band() returns None if the lookup failed --
        # that's fine, it just means no weather filtering is applied below.

    items = ClothingItem.objects.filter(owner=user)

    def matching_items(category):
        return [
            item
            for item in items.filter(category=category)
            if _item_fits_context(item, occasion, weather_band)
        ]

    tops = matching_items(ClothingItem.Category.TOP)
    bottoms = matching_items(ClothingItem.Category.BOTTOM)
    shoes = matching_items(ClothingItem.Category.SHOES)
    outerwear = matching_items(ClothingItem.Category.OUTERWEAR)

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
        if not _styles_compatible(outfit_items):
            continue  # e.g. athletic leggings with dress shoes

        candidates.append(outfit_items)
        if len(candidates) >= MAX_CANDIDATES:
            break

    random.Random(seed).shuffle(candidates)

    # Stable sort: within each feedback rank, the shuffled order is preserved.
    ranks = _feedback_ranks(user)
    candidates.sort(key=lambda o: ranks.get(frozenset(i.id for i in o), 1))
    return candidates if limit is None else candidates[:limit]
