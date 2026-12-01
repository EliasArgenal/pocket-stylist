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
from collections import Counter
from datetime import timedelta

from django.utils import timezone

from closet.models import ClothingItem
from closet.formality import ITEM_TYPE_FORMALITY
from .colors import outfit_colors_ok
from .models import Outfit, WearLog
from .weather import get_current_weather_band


# Upper bound on combos built before ranking, so a huge closet can't blow up
# the product loop. Feedback ranking only reorders within this pool.
MAX_CANDIDATES = 3000

# Once the user has disliked this many outfits with the same color combo, that
# combo is pushed down the suggestions (ranked lower, never banned).
DISLIKE_THRESHOLD = 3

# An outfit worn within the last this-many days (per the wear log) drops below
# unrated outfits in suggestions. Lower, never hidden.
RECENT_WEAR_DAYS = 3
RECENTLY_WORN_RANK = 1.2  # unrated = 1, so this is just below them

# Colors the "Best next buy" search tries for each category.
BEST_BUY_COLORS = ["black", "white", "gray", "navy", "beige", "brown", "blue", "red", "green"]
BEST_BUY_CATEGORIES = [
    ClothingItem.Category.TOP,
    ClothingItem.Category.BOTTOM,
    ClothingItem.Category.SHOES,
    ClothingItem.Category.OUTERWEAR,
]
# Product types tried in each category (the values of ClothingItem.itemType).
BEST_BUY_TYPES = {
    "TOP": ["TEE", "LONG_SLEEVE", "BUTTON_DOWN", "BLOUSE", "POLO", "TANK", "SWEATER", "HOODIE", "ATHLETIC_SHIRT"],
    "BOTTOM": ["JEANS", "TROUSERS", "CHINOS", "SHORTS", "ATHLETIC_SHORTS", "LEGGINGS", "SKIRT", "JOGGERS"],
    "SHOES": ["SNEAKERS", "DRESS_SHOES", "BOOTS", "SANDALS", "LOAFERS"],
    "OUTERWEAR": ["JACKET", "PUFFER", "BLAZER", "COAT", "CARDIGAN"],
}

# Colors that go with the most things. Used to break ties between suggestions.
VERSATILE_COLORS = {"black", "white", "gray", "navy", "beige"}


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


def _color_key(items) -> str:
    """Order-independent color combo, e.g. "black+blue+white"."""
    colors = {(i.color or "").strip().lower() for i in items}
    return "+".join(sorted(c for c in colors if c))


def _removed_combos(user) -> set:
    """Item sets (as frozensets of ids) of outfits the user removed. These are
    hidden from suggestions for good."""
    removed = Outfit.objects.filter(owner=user, removed=True).prefetch_related("items")
    return {frozenset(item.id for item in o.items.all()) for o in removed}


def _recently_worn_combos(user, days=RECENT_WEAR_DAYS) -> set:
    """Item sets (as frozensets of ids) of outfits logged as worn today or in
    the previous days-1 days, e.g. days=3 covers today, yesterday and 2 days ago."""
    cutoff = timezone.localdate() - timedelta(days=days)
    logs = (
        WearLog.objects.filter(owner=user, date__gt=cutoff)
        .select_related("outfit")
        .prefetch_related("outfit__items")
    )
    return {frozenset(item.id for item in log.outfit.items.all()) for log in logs}


def _disliked_color_counts(user) -> Counter:
    """How many outfits the user disliked (thumbs down or removed) per color
    combo, e.g. {"black+blue": 3}."""
    from django.db.models import Q

    disliked = (
        Outfit.objects.filter(owner=user)
        .filter(Q(rating=Outfit.Rating.DOWN) | Q(removed=True))
        .prefetch_related("items")
    )
    return Counter(_color_key(o.items.all()) for o in disliked)

# Pattern values that mean "no pattern": the tagger writes "solid" for plain
# garments and "" when it's unsure or the item isn't processed yet.
NO_PATTERN = {"", "solid"}

# Items in one outfit may differ by at most this many formality levels
# (1 athletic, 2 casual, 3 smart casual, 4 formal; see closet/formality.py).
MAX_FORMALITY_GAP = 1


def _patterns_ok(outfit_items) -> bool:
    """At most one patterned piece per outfit (stripes + plaid clash)."""
    patterned = sum(1 for i in outfit_items if (i.pattern or "").strip().lower() not in NO_PATTERN)
    return patterned <= 1


def _formality_ok(outfit_items) -> bool:
    """Pieces must be within MAX_FORMALITY_GAP levels of each other, so
    leggings never go with dress shoes. Items with no (or an unknown) type fit anything."""
    levels = [ITEM_TYPE_FORMALITY[i.item_type] for i in outfit_items if i.item_type in ITEM_TYPE_FORMALITY]
    return len(levels) < 2 or max(levels) - min(levels) <= MAX_FORMALITY_GAP

def _generate_combos(tops, bottoms, shoes, outerwear, cap=None, skip=None, jacket_optional=True):
    """
    Every valid outfit built from the given lists: one top + bottom + shoes,
    jacket optional, with colors and styles compatible. `skip` is a set of
    item-id frozensets to leave out (removed outfits); `cap` stops early.
    Shared by suggest_outfits and best_next_buy so both use the same rules.
    """
    # None = no jacket (optional). jacket_optional=False forces a jacket, used
    # to count only the outfits a new jacket adds.
    outerwear_choices = list(outerwear) + ([None] if jacket_optional else [])
    count = 0
    for top, bottom, shoe, jacket in itertools.product(tops, bottoms, shoes, outerwear_choices):
        outfit_items = [top, bottom, shoe]
        if jacket is not None:
            outfit_items.append(jacket)
        if not outfit_colors_ok(outfit_items):
            continue  # colors clash, skip this combo
        if not _styles_compatible(outfit_items):
            continue  # e.g. athletic leggings with dress shoes
        if not _patterns_ok(outfit_items):
            continue  # two patterned pieces clash
        if not _formality_ok(outfit_items):
            continue  # e.g. a tee with dress shoes
        if skip and frozenset(i.id for i in outfit_items) in skip:
            continue  # the user removed this exact outfit

        yield outfit_items
        count += 1
        if cap is not None and count >= cap:
            return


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

    candidates = list(
        _generate_combos(tops, bottoms, shoes, outerwear, cap=MAX_CANDIDATES, skip=_removed_combos(user))
    )

    random.Random(seed).shuffle(candidates)

    # Stable sort: within each feedback rank, the shuffled order is preserved.
    # A thumbs-up on the exact outfit always wins (0). Otherwise a color combo
    # the user has disliked DISLIKE_THRESHOLD+ times drops to 1.5, below
    # unrated (1) but above an exact thumbs-down (2).
    ranks = _feedback_ranks(user)
    disliked = _disliked_color_counts(user)
    recent = _recently_worn_combos(user)

    def rank(outfit_items):
        key = frozenset(i.id for i in outfit_items)
        exact = ranks.get(key, 1)
        if exact == 1 and disliked[_color_key(outfit_items)] >= DISLIKE_THRESHOLD:
            result = 1.5
        else:
            result = exact
        # Worn in the last few days: never ahead of an unrated outfit, even a
        # thumbs-up one. max() keeps thumbs-downs and disliked combos lower still.
        if key in recent:
            result = max(result, RECENTLY_WORN_RANK)
        return result

    candidates.sort(key=rank)
    return candidates if limit is None else candidates[:limit]


def best_next_buy_candidates(user):
    """
    Fast version. Every (category, item_type, color) the user doesn't own yet
    that would unlock at least one new outfit, as
    [{"category", "item_type", "color", "new_outfits"}] (unsorted).

    A pretend item only creates NEW outfits that contain it, so instead of
    rebuilding every outfit we only build the ones with the pretend item in
    them (it x the user's existing items in the other categories). The pattern
    and formality rules apply, because the pretend item carries its type.
    """
    items = list(ClothingItem.objects.filter(owner=user))
    by_cat = {cat: [i for i in items if i.category == cat] for cat in BEST_BUY_CATEGORIES}

    results = []
    for cat in BEST_BUY_CATEGORIES:
        owned = {(i.item_type, (i.color or "").strip().lower()) for i in by_cat[cat]}
        for item_type in BEST_BUY_TYPES[cat]:
            for color in BEST_BUY_COLORS:
                if (item_type, color) in owned:
                    continue  # they already own this exact type in this color
                ghost = ClothingItem(owner=user, category=cat, item_type=item_type, color=color)  # never saved
                # The pretend item is the only one in its category, so every combo
                # built here contains it. For a jacket, require it (a combo with no
                # jacket already existed and isn't new).
                lists = {**by_cat, cat: [ghost]}
                new = sum(1 for _ in _generate_combos(
                    lists[ClothingItem.Category.TOP],
                    lists[ClothingItem.Category.BOTTOM],
                    lists[ClothingItem.Category.SHOES],
                    lists[ClothingItem.Category.OUTERWEAR],
                    jacket_optional=(cat != ClothingItem.Category.OUTERWEAR),
                ))
                if new > 0:
                    results.append({"category": str(cat), "item_type": item_type,
                                    "color": color, "new_outfits": new})
    return results


def best_next_buy(user, seed=None):
    """
    One suggestion per category (TOP, BOTTOM, SHOES, OUTERWEAR), e.g. "white
    sneakers unlock 40 outfits", as [{"category", "item_type", "color",
    "new_outfits"}] in that category order. A category with nothing to unlock
    is left out.

    Within a category: the most new outfits wins. Ties go to a color the user
    doesn't own in that category yet, then to a versatile color, and anything
    still tied is picked at random (pass `seed` for a repeatable pick), so the
    list isn't always the first neutral.
    """
    rng = random.Random(seed)
    candidates = best_next_buy_candidates(user)
    items = list(ClothingItem.objects.filter(owner=user))

    picks = []
    for cat in BEST_BUY_CATEGORIES:
        in_cat = [c for c in candidates if c["category"] == str(cat)]
        if not in_cat:
            continue
        owned_colors = {(i.color or "").strip().lower() for i in items if i.category == cat}

        def sort_key(c):
            return (-c["new_outfits"], c["color"] in owned_colors, c["color"] not in VERSATILE_COLORS)

        best_key = min(sort_key(c) for c in in_cat)
        picks.append(rng.choice([c for c in in_cat if sort_key(c) == best_key]))
    return picks


def best_next_buy_slow(user, top_n=None):
    """
    v1 (brute force, kept as the reference the tests compare against): for
    every category x type x basic color the user doesn't own yet, pretend they
    own it, rebuild ALL outfits, and count how many more valid outfits that
    gives. Returns every candidate with new outfits, biggest unlock first
    (only the first `top_n` if given).
    """
    items = list(ClothingItem.objects.filter(owner=user))
    by_cat = {cat: [i for i in items if i.category == cat] for cat in BEST_BUY_CATEGORIES}

    def total(lists):
        return sum(1 for _ in _generate_combos(
            lists[ClothingItem.Category.TOP],
            lists[ClothingItem.Category.BOTTOM],
            lists[ClothingItem.Category.SHOES],
            lists[ClothingItem.Category.OUTERWEAR],
        ))

    baseline = total(by_cat)
    results = []
    for cat in BEST_BUY_CATEGORIES:
        owned = {(i.item_type, (i.color or "").strip().lower()) for i in by_cat[cat]}
        for item_type in BEST_BUY_TYPES[cat]:
            for color in BEST_BUY_COLORS:
                if (item_type, color) in owned:
                    continue
                ghost = ClothingItem(owner=user, category=cat, item_type=item_type, color=color)  # never saved
                lists = {**by_cat, cat: by_cat[cat] + [ghost]}
                new = total(lists) - baseline
                if new > 0:
                    results.append({"category": str(cat), "item_type": item_type,
                                    "color": color, "new_outfits": new})

    results.sort(key=lambda r: r["new_outfits"], reverse=True)
    return results if top_n is None else results[:top_n]