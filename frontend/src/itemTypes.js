// The 28 item_type values the backend accepts (ClothingItem.itemType in
// backend/closet/models.py), grouped by the category they belong to.
// Values must match the backend exactly; labels are display-only.
// ACCESSORY has no types, so nothing is listed for it.
export const ITEM_TYPES_BY_CATEGORY = {
  TOP: [
    { value: "TEE", label: "Tee" },
    { value: "LONG_SLEEVE", label: "Long-sleeve tee" },
    { value: "BUTTON_DOWN", label: "Button down" },
    { value: "BLOUSE", label: "Blouse" },
    { value: "POLO", label: "Polo" },
    { value: "TANK", label: "Tank" },
    { value: "SWEATER", label: "Sweater" },
    { value: "HOODIE", label: "Hoodie" },
    { value: "ATHLETIC_SHIRT", label: "Athletic shirt" },
  ],
  BOTTOM: [
    { value: "JEANS", label: "Jeans" },
    { value: "TROUSERS", label: "Trousers" },
    { value: "CHINOS", label: "Chinos" },
    { value: "SHORTS", label: "Shorts" },
    { value: "ATHLETIC_SHORTS", label: "Athletic shorts" },
    { value: "LEGGINGS", label: "Leggings" },
    { value: "SKIRT", label: "Skirt" },
    { value: "JOGGERS", label: "Joggers" },
  ],
  SHOES: [
    { value: "SNEAKERS", label: "Sneakers" },
    { value: "DRESS_SHOES", label: "Dress shoes" },
    { value: "BOOTS", label: "Boots" },
    { value: "SANDALS", label: "Sandals" },
    { value: "LOAFERS", label: "Loafers" },
  ],
  OUTERWEAR: [
    { value: "JACKET", label: "Jacket" },
    { value: "PUFFER", label: "Puffer" },
    { value: "BLAZER", label: "Blazer" },
    { value: "COAT", label: "Coat" },
    { value: "CARDIGAN", label: "Cardigan" },
  ],
  SOCKS: [{ value: "SOCKS", label: "Socks" }],
};

const ALL_TYPES = Object.values(ITEM_TYPES_BY_CATEGORY).flat();

// The types you can pick for a category ([] for ACCESSORY or no category).
export function typesForCategory(category) {
  return ITEM_TYPES_BY_CATEGORY[category] ?? [];
}

// True if `type` is one of the allowed types for `category`.
export function typeFitsCategory(type, category) {
  return typesForCategory(category).some((t) => t.value === type);
}

// "HOODIE" -> "Hoodie". Unknown values fall back to the raw string.
export function typeLabel(value) {
  return ALL_TYPES.find((t) => t.value === value)?.label ?? value ?? "";
}
