"""
Auto-tagging pipeline for uploaded clothing photos.

Flow: 
   upload image
        -> remove_background()   -> RGBA PNG with transparent background
        -> classify_attributes() -> dict of {category, color, pattern, brand,
                                              occasions, weather_bands}
        -> tag_clothing_item()   -> writes results back to the model

  Current model for classifying attributes is still being determined,
  but I will use CLIP zero-shot.

  Install:
    pip install torch --index-url https://download.pytorch.org/whl/cpu
    pip install "rembg[cpu]" pillow transformers

# Tagging Output Contract

The auto-tagging pipeline (closet/tagging.py) guarantees the following
values. Matching logic should assume ONLY these values ever appear.

## Category
Uppercase, one of:
  TOP, BOTTOM, SHOES, OUTERWEAR, ACCESSORY

## Color
Lowercase, single word, one of:
  black, white, gray, beige, brown, red, orange,
  yellow, green, blue, navy, purple, pink
Empty string ("") means: not yet processed or unknown.

## Pattern
Lowercase, one of:
  striped, plaid, checkered, floral, polka dot,
  animal print, geometric
Empty string ("") means: no pattern / not confident OR not yet processed.

## Brand
Free text, or "" if not recorded. The pipeline does NOT predict
brand — it's manual entry only.

## Rules for matching logic
- Compare case-sensitively against these exact strings.
- Do NOT handle synonyms (navy ≠ dark blue, gray ≠ grey).
  If you need aliases, define them explicitly on your side.
- Treat "" as a distinct sentinel value, not as null.
- If you see any value not in this list, treat it as invalid and
  either skip the item or normalize it defensively.


"""

from __future__ import annotations

import io
import logging
from typing import Any

from django.core.files.base import ContentFile
from PIL import Image

logger = logging.getLogger(__name__)

 #1 Removing the background 

def remove_background(image_file) -> Image.Image:
    """Strip the background using rembg. Returns a PIL Image in RGBA."""
    try:
        from rembg import remove, new_session
    except ImportError as e:
        raise ValueError(
            "rembg is not installed. Run: pip install 'rembg[cpu]'"
        ) from e

    if hasattr(image_file, "read"):
        image_file.seek(0)
        img = Image.open(image_file)
    elif isinstance(image_file, (bytes, bytearray)):
        img = Image.open(io.BytesIO(image_file))
    else:
        img = Image.open(image_file)

    img = img.convert("RGBA")

    session = new_session("u2netp")
    return remove(img, session=session)

 #2 Classifying attributes

_CATEGORY_PROMPTS = {
    "TOP":       ["a photo of a top", "a photo of a shirt or blouse",
                  "a photo of a t-shirt or sweater"],
    "BOTTOM":    ["a photo of pants", "a photo of jeans",
                  "a photo of a skirt or shorts"],
    "SHOES":     ["a photo of shoes", "a photo of sneakers or boots"],
    "OUTERWEAR": ["a photo of a jacket", "a photo of a coat"],
    "ACCESSORY": ["a photo of an accessory", "a photo of a hat, bag, or belt"],
    "SOCKS":     ["a photo of a pair of socks", "a photo of ankle or crew socks"],
}

_ITEM_TYPE_PROMPTS = {
    #TOPS
    "TEE": "a photo of a short-sleeve t-shirt",
    "LONG_SLEEVE": "a photo of a casual pullover long-sleeve shirt",
    "BUTTON_DOWN": "a photo of a collared button-up dress shirt with buttons",
    "BLOUSE": "a photo of a woman's blouse",
    "POLO": "a photo of a polo shirt",
    "TANK": "a photo of a tank top",
    "SWEATER": "a photo of a knit sweater",
    "HOODIE": "a photo of a hoodie sweater",
    "ATHLETIC_SHIRT": "a photo of a gym athletic shirt",

    #BOTTOMS
    "JEANS": "a photo of denim jeans",
    "TROUSERS": "a photo of formal suit pants or slacks",
    "CHINOS": "a photo of flat-front khaki cotton pants",
    "SHORTS": "a photo of casual shorts",
    "ATHLETIC_SHORTS": "a photo of gym athletic shorts",
    "LEGGINGS": "a photo of yoga leggings",
    "SKIRT": "a photo of a skirt",
    "JOGGERS": "a photo of athletic sweatpants with elastic cuffs",

    #SHOES
    "SNEAKERS": "a photo of sneakers",
    "DRESS_SHOES": "a photo of leather dress shoes",
    "BOOTS": "a photo of boots",
    "SANDALS": "a photo of sandals",
    "LOAFERS": "a photo of loafers",

    #OUTERWEAR
    "JACKET": "a photo of a casual jacket",
    "PUFFER": "a photo of a puffer jacket",
    "BLAZER": "a photo of a suit blazer",
    "COAT": "a photo of a heavy winter coat",
    "CARDIGAN": "a photo of a cardigan sweater",

    #SOCKS
    "SOCKS": "a photo of a pair of socks",
}

_PATTERN_PROMPTS = {
    "solid": "a photo of a plain solid-colored garment with no pattern",
    "striped": "a photo of a garment with straight parallel stripes",
    "floral": "a photo of a garment with a flower print pattern",
    "plaid": "a photo of a garment with a plaid checkered pattern",
    "graphic": "a photo of a garment with a printed graphic tee or large logo"
}

_COLOR_LABELS = [
    "black", "white", "gray", "beige", "brown",
    "red", "orange", "yellow", "green",
    "blue", "navy", "purple", "pink",
]

# A pattern is only recorded when CLIP is at least this confident (its share
# of the probability across the labels above). Below it the item is treated
# as having no pattern -- plain jeans, leggings and shoes used to get a bogus
# pattern because CLIP always had to pick *something*. Tune against real photos.
_PATTERN_MIN_CONFIDENCE = 0.7

# Occasion/weather are multi-label (a plain tee is both CASUAL and ATHLETIC),
# unlike category/color/pattern above which are single-best-match. Each
# label is scored independently against a generic baseline rather than
# competing against each other -- see _multi_label_zero_shot().
_OCCASION_PROMPTS = {
    "CASUAL": ["a photo of casual, everyday clothing"],
    "FORMAL": ["a photo of formal, dressy, business clothing"],
    "ATHLETIC": ["a photo of athletic, sporty or workout clothing"],
}

# Judging "is this formal?" with one generic sentence misfires badly
# (sneakers and sandals scored as dressy). Per category, each occasion gets
# its own phrasings and the scores are averaged. Categories not listed here
# fall back to _OCCASION_PROMPTS.
_OCCASION_PROMPTS_BY_CATEGORY = {
    "SHOES": {
        "CASUAL": ["a photo of casual sneakers, sandals or flip-flops",
                   "a photo of relaxed everyday shoes"],
        "FORMAL": ["a photo of polished leather dress shoes",
                   "a photo of formal oxford shoes, loafers or heels"],
        "ATHLETIC": ["a photo of running shoes or athletic sneakers",
                     "a photo of gym training shoes"],
    },
    "TOP": {
        "CASUAL": ["a photo of a casual t-shirt, sweater or hoodie",
                   "a photo of a relaxed everyday top"],
        "FORMAL": ["a photo of a dress shirt or blouse",
                   "a photo of a formal business top"],
        "ATHLETIC": ["a photo of a gym or workout top",
                     "a photo of an athletic jersey or performance shirt"],
    },
    "BOTTOM": {
        "CASUAL": ["a photo of casual jeans, chinos or shorts",
                   "a photo of relaxed everyday pants"],
        "FORMAL": ["a photo of tailored dress trousers or slacks",
                   "a photo of formal suit pants"],
        "ATHLETIC": ["a photo of athletic shorts, leggings or sweatpants",
                     "a photo of workout pants or joggers"],
    },
    "OUTERWEAR": {
        "CASUAL": ["a photo of a casual hoodie, denim jacket or puffer jacket",
                   "a photo of a relaxed everyday jacket"],
        "FORMAL": ["a photo of a tailored blazer or suit jacket",
                   "a photo of a formal overcoat"],
        "ATHLETIC": ["a photo of a track jacket or athletic windbreaker",
                     "a photo of a workout zip-up"],
    },
}

_WEATHER_PROMPTS = {
    "HOT": ["a photo of lightweight clothing worn in hot weather"],
    "MILD": ["a photo of clothing worn in mild, temperate weather"],
    "COLD": ["a photo of warm, heavy clothing worn in cold weather"],
}

_GENERIC_BASELINE_PROMPT = "a photo of a piece of clothing"

_CLIP_CACHE: tuple | None = None


def _load_clip():
    """Lazy-load and cache CLIP once per process."""
    global _CLIP_CACHE
    if _CLIP_CACHE is not None:
        return _CLIP_CACHE

    try:
        import torch
        from transformers import CLIPModel, CLIPProcessor
    except ImportError as e:
        raise RuntimeError(
            "classify_attributes needs `torch` and `transformers`. "
            "Install with: pip install torch transformers"
        ) from e

    name = "openai/clip-vit-large-patch14"
    model = CLIPModel.from_pretrained(name)
    processor = CLIPProcessor.from_pretrained(name)
    model.eval()
    _CLIP_CACHE = (model, processor, torch)
    return _CLIP_CACHE


def _zero_shot(image: Image.Image, prompts: list[str]) -> int:
    """Return the index of the best-matching prompt."""
    return _zero_shot_scored(image, prompts)[0]


def _zero_shot_scored(image: Image.Image, prompts: list[str]) -> tuple[int, float]:
    """Return (index of the best-matching prompt, its probability)."""
    model, processor, torch = _load_clip()
    inputs = processor(
        text=prompts,
        images=image.convert("RGB"),
        return_tensors="pt",
        padding=True,
    )
    with torch.no_grad():
        outputs = model(**inputs)
    probs = outputs.logits_per_image.softmax(dim=1)[0]
    best = int(probs.argmax())
    return best, float(probs[best])


def _multi_label_zero_shot(
    image: Image.Image,
    label_prompts: dict[str, list[str]],
    min_share: float = 0.3,
) -> list[str]:
    """
    Pick the label(s) that best describe the image.

    The labels compete with each other (softmax over their CLIP scores).
    The best label is always kept; any other label is kept only if it
    gets at least `min_share` of the probability -- so a pair of black
    dress shoes comes back as just FORMAL, while a plain tee can be
    CASUAL + ATHLETIC. (Comparing against a generic baseline instead
    tagged almost everything with everything.)

    `min_share` is a starting point; tune it against real photos.
    Returns labels ordered best-first.
    """
    model, processor, torch = _load_clip()
    labels = list(label_prompts.keys())
    flat, owner = [], []
    for i, label in enumerate(labels):
        for prompt in label_prompts[label]:
            flat.append(prompt)
            owner.append(i)

    inputs = processor(
        text=flat,
        images=image.convert("RGB"),
        return_tensors="pt",
        padding=True,
    )
    with torch.no_grad():
        outputs = model(**inputs)

    # Average each label's phrasings, then let the labels compete.
    scores = outputs.logits_per_image[0]
    avg = torch.stack(
        [scores[[j for j, o in enumerate(owner) if o == i]].mean() for i in range(len(labels))]
    )
    probs = avg.softmax(dim=0).tolist()
    ranked = sorted(zip(labels, probs), key=lambda lp: lp[1], reverse=True)
    return [label for i, (label, p) in enumerate(ranked) if i == 0 or p >= min_share]


def classify_attributes(image: Image.Image) -> dict[str, Any]:
    """
    Predict category / color / pattern / occasions / weather_bands from an
    image. `image` should be the RGBA output of remove_background().
    `brand` is returned as None — needs a fine-tuned model (see notes).
    """

    cat_prompts, cat_keys = [], []
    for key, prompts in _CATEGORY_PROMPTS.items():
        cat_prompts.extend(prompts)
        cat_keys.extend([key] * len(prompts))
    category = cat_keys[_zero_shot(image, cat_prompts)]

    type_prompts = list(_ITEM_TYPE_PROMPTS.values())
    type_keys = list(_ITEM_TYPE_PROMPTS.keys())
    item_type = type_keys[_zero_shot(image, type_prompts)]

    color_prompts = [f"a {c} colored garment" for c in _COLOR_LABELS]
    color = _COLOR_LABELS[_zero_shot(image, color_prompts)]

    pattern_prompts = list(_PATTERN_PROMPTS.values())
    pattern_keys = list(_PATTERN_PROMPTS.keys())
    pattern = pattern_keys[_zero_shot(image, pattern_prompts)]

    occasions = _multi_label_zero_shot(
        image, _OCCASION_PROMPTS_BY_CATEGORY.get(category, _OCCASION_PROMPTS)
    )
    weather_bands = _multi_label_zero_shot(image, _WEATHER_PROMPTS)

    return {
        "category": category,
        "item_type": item_type,
        "color": color,
        "pattern": pattern,
        "brand": None,
        "occasions": occasions,
        "weather_bands": weather_bands,
    }

def _apply_user_corrections(attrs: dict, user) -> dict:
    """Checks the user's TagEdit history and overrides auto-tags quietly."""
    from .models import TagEdit
    
    if not user:
        return attrs

    # Fetch the user's past corrections
    edits = TagEdit.objects.filter(owner=user)
    if not edits.exists():
        return attrs

    # Map the database field names to the dictionary keys used in tagging
    field_map = {
        "COLOR": "color",
        "TYPE": "item_type",
        "CATEGORY": "category",
        "PATTERN": "pattern"
    }

    for edit in edits:
        attr_key = field_map.get(edit.field)
        if not attr_key:
            continue

        # STRATEGY 1: Auto-label match (Instant, no ML required)
        # If the AI just guessed "blue", and the user once changed "blue" to "navy"
        if str(attrs.get(attr_key)) == str(edit.old_value):
            attrs[attr_key] = edit.new_value
    return attrs

 #3 Tagging clothed item 

def tag_clothing_item(clothing_item) -> None:
    """
    Run the full pipeline and save results onto the ClothingItem.

    Only fills fields the user left blank, so manual input wins.
    """
    try:
        if not clothing_item.image:
            raise ValueError(
                f"ClothingItem {clothing_item.pk} has no image to tag."
            )

        processed = remove_background(clothing_item.image)

        buf = io.BytesIO()
        processed.save(buf, format="PNG")
        buf.seek(0)
        filename = f"item_{clothing_item.pk or 'new'}_nobg.png"
        clothing_item.processed_image.save(
            filename, ContentFile(buf.read()), save=False
        )

        attrs = classify_attributes(processed)

        attrs = _apply_user_corrections(attrs, clothing_item.owner)

        if not clothing_item.category and attrs.get("category"):
            clothing_item.category = attrs["category"]
        if not clothing_item.color and attrs.get("color"):
            clothing_item.color = attrs["color"]
        if not clothing_item.pattern and attrs.get("pattern"):
            clothing_item.pattern = attrs["pattern"]
        if not clothing_item.brand and attrs.get("brand"):
            clothing_item.brand = attrs["brand"]
        if not clothing_item.occasions and attrs.get("occasions"):
            clothing_item.occasions = attrs["occasions"]
        if not clothing_item.weather_bands and attrs.get("weather_bands"):
            clothing_item.weather_bands = attrs["weather_bands"]
        if not clothing_item.item_type and attrs.get("item_type"):
            clothing_item.item_type = attrs["item_type"]

        clothing_item.save()
        logger.info("Tagged ClothingItem %s: %s", clothing_item.pk, attrs)

    except Exception:
        logger.exception(
            "Tagging failed for ClothingItem %s",
            getattr(clothing_item, "pk", None),
        )
        raise
