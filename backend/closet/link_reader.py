import json
import logging
import requests
from bs4 import BeautifulSoup
from typing import Any

logger = logging.getLogger(__name__)

# A normal browser user-agent to avoid immediate bot blocks
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

def read_product_link(url: str) -> dict[str, Any]:
    """
    Fetches a product page and extracts name, image_url, color, and brand.
    Falls back gracefully if sites block requests or render via JS.
    """
    result = {
        "name": None,
        "image_url": None,
        "color": None,
        "brand": None,
    }

    try:
        # Short timeout (5 seconds) to prevent hanging the app
        response = requests.get(url, headers=HEADERS, timeout=5)
        response.raise_for_status()
    except Exception as e:
        logger.warning(f"Failed to fetch {url}: {e}")
        return result

    soup = BeautifulSoup(response.text, "html.parser")

    # --- STRATEGY 1: JSON-LD (schema.org/Product) ---
    # This is the most reliable source if the retailer provides it.
    scripts = soup.find_all("script", type="application/ld+json")
    for script in scripts:
        try:
            data = json.loads(script.string)
            # JSON-LD can be a single dict, a list, or a graph
            items = []
            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                if "@graph" in data:
                    items = data["@graph"]
                else:
                    items = [data]

            for item in items:
                if not isinstance(item, dict):
                    continue
                
                # Check if this item is a Product
                item_type = item.get("@type")
                if item_type == "Product" or (isinstance(item_type, list) and "Product" in item_type):
                    
                    if not result["name"] and "name" in item:
                        result["name"] = str(item["name"])
                    
                    if not result["image_url"] and "image" in item:
                        img = item["image"]
                        if isinstance(img, str):
                            result["image_url"] = img
                        elif isinstance(img, list) and img:
                            result["image_url"] = str(img[0])
                        elif isinstance(img, dict) and "url" in img:
                            result["image_url"] = str(img["url"])
                    
                    if not result["brand"] and "brand" in item:
                        brand = item["brand"]
                        if isinstance(brand, str):
                            result["brand"] = brand
                        elif isinstance(brand, dict) and "name" in brand:
                            result["brand"] = str(brand["name"])
                    
                    if not result["color"] and "color" in item:
                        result["color"] = str(item["color"])

        except Exception:
            continue

    # If JSON-LD gave us the essentials, we can stop here.
    # (We still continue if we are missing brand or color, OG might not have them anyway).
    if result["name"] and result["image_url"] and result["brand"] and result["color"]:
        return result

    # --- STRATEGY 2: OpenGraph Tags ---
    if not result["name"]:
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            result["name"] = str(og_title["content"])

    if not result["image_url"]:
        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            result["image_url"] = str(og_image["content"])

    # --- STRATEGY 3: HTML <title> ---
    if not result["name"]:
        title = soup.find("title")
        if title and title.string:
            result["name"] = title.string.strip()

    return result