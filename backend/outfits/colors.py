"""
Color-compatibility logic based on hue distance on the color wheel.

ClothingItem.color is free text from the CLIP tagger, so every label
gets mapped to a hue angle (0-360) once, then compatibility is just
geometry on that circle.
"""

NEUTRALS = {"black", "white", "gray", "grey", "beige", "tan", "cream",
            "brown", "navy", "denim", "khaki", "ivory", "charcoal", "silver"}

HUE_MAP = {
    "red": 0, "crimson": 0, "maroon": 0, "burgundy": 0,
    "orange": 30, "rust": 25, "coral": 15,
    "yellow": 60, "gold": 50, "mustard": 55,
    "lime": 90,
    "green": 120, "olive": 100, "forest green": 130, "sage": 110,
    "teal": 170,
    "cyan": 180, "turquoise": 175,
    "blue": 210, "sky blue": 200, "royal blue": 220,
    "purple": 270, "lavender": 260, "violet": 275,
    "magenta": 300,
    "pink": 330, "hot pink": 320, "salmon": 10,
}


def get_hue(color_label: str):
    label = (color_label or "").strip().lower()
    if not label or label in NEUTRALS:
        return None
    return HUE_MAP.get(label)


def hue_distance(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360
    return min(d, 360 - d)


def colors_compatible(color_a: str, color_b: str) -> bool:
    ha, hb = get_hue(color_a), get_hue(color_b)
    if ha is None or hb is None:
        return True
    d = hue_distance(ha, hb)
    return d <= 40 or d >= 150


def outfit_colors_ok(items) -> bool:
    colors = [i.color for i in items]
    return all(
        colors_compatible(colors[i], colors[j])
        for i in range(len(colors))
        for j in range(i + 1, len(colors))
    )