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
Empty string ("") means: solid (no pattern) OR not yet processed.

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

_COLOR_LABELS = [
    "black", "white", "gray", "beige", "brown",
    "red", "orange", "yellow", "green",
    "blue", "navy", "purple", "pink",
]

_PATTERN_LABELS = [
    "solid", "striped", "plaid", "checkered",
    "floral", "polka dot", "animal print", "geometric",
]

# Occasion/weather are multi-label (a plain tee is both CASUAL and ATHLETIC),
# unlike category/color/pattern above which are single-best-match. Each
# label is scored independently against a generic baseline rather than
# competing against each other -- see _multi_label_zero_shot().
_OCCASION_PROMPTS = {
    "CASUAL": "a photo of casual, everyday clothing",
    "FORMAL": "a photo of formal, dressy clothing",
    "ATHLETIC": "a photo of athletic or workout clothing",
}

_WEATHER_PROMPTS = {
    "HOT": "a photo of lightweight clothing worn in hot weather",
    "MILD": "a photo of clothing worn in mild, temperate weather",
    "COLD": "a photo of warm, heavy clothing worn in cold weather",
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

    name = "openai/clip-vit-base-patch32"
    model = CLIPModel.from_pretrained(name)
    processor = CLIPProcessor.from_pretrained(name)
    model.eval()
    _CLIP_CACHE = (model, processor, torch)
    return _CLIP_CACHE


def _zero_shot(image: Image.Image, prompts: list[str]) -> int:
    """Return the index of the best-matching prompt."""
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
    return int(probs.argmax())


def _multi_label_zero_shot(
    image: Image.Image,
    label_prompts: dict[str, str],
    margin: float = 0.01,
) -> list[str]:
    """
    Keep labels whose CLIP cosine similarity exceeds the generic
    baseline by at least `margin`.

    Raw absolute similarity doesn't work: every clothing-related prompt
    scores 0.22-0.30 on every clothing image, so an absolute threshold
    either tags nothing or tags everything. Comparing against a generic
    clothing baseline isolates the signal: how much MORE this image looks
    like "formal clothing" than like generic clothing.

    `margin` is a starting point; tune it against real photos.
    """
    model, processor, torch = _load_clip()
    labels = list(label_prompts.keys())
    prompts = list(label_prompts.values())

    all_prompts = prompts + [_GENERIC_BASELINE_PROMPT]
    inputs = processor(
        text=all_prompts,
        images=image.convert("RGB"),
        return_tensors="pt",
        padding=True,
    )
    with torch.no_grad():
        outputs = model(**inputs)

    sims = (outputs.logits_per_image[0] / 100).tolist()
    baseline_sim = sims[-1]
    label_sims = sims[:-1]

    return [
        label
        for label, sim in zip(labels, label_sims)
        if sim - baseline_sim >= margin
    ]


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

    color_prompts = [f"a {c} colored garment" for c in _COLOR_LABELS]
    color = _COLOR_LABELS[_zero_shot(image, color_prompts)]

    pattern_prompts = [f"a garment with a {p} pattern" for p in _PATTERN_LABELS]
    pattern = _PATTERN_LABELS[_zero_shot(image, pattern_prompts)]

    occasions = _multi_label_zero_shot(image, _OCCASION_PROMPTS)
    weather_bands = _multi_label_zero_shot(image, _WEATHER_PROMPTS)

    return {
        "category": category,
        "color": color,
        "pattern": "" if pattern == "solid" else pattern,
        "brand": None,
        "occasions": occasions,
        "weather_bands": weather_bands,
    }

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

        clothing_item.save()
        logger.info("Tagged ClothingItem %s: %s", clothing_item.pk, attrs)

    except Exception:
        logger.exception(
            "Tagging failed for ClothingItem %s",
            getattr(clothing_item, "pk", None),
        )
        raise
