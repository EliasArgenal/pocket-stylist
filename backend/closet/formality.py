"""
Mapping of ClothingItem.item_type formality level (1-4).

Used by the outfit matching logic and exposed in the API.

Levels:
    1 = ATHLETIC
    2 = CASUAL
    3 = SMART_CASUAL 
    4 = FORMAL
"""
ITEM_TYPE_FORMALITY = {

    #ATHLETIC
    "ATHLETIC_SHIRT": 1,
    "ATHLETIC_SHORTS": 1,
    "LEGGINGS": 1,
    "JOGGERS": 1,

    #CASUAL
    "TEE": 2,
    "LONG_SLEEVE": 2,
    "TANK": 2,
    "HOODIE": 2,
    "JEANS": 2,
    "SHORTS": 2,
    "SNEAKERS": 2,
    "SANDALS": 2,
    "PUFFER": 2,
    "JACKET": 2,

    #SMART_CASUAL
    "POLO": 3,
    "SWEATER": 3,
    "CHINOS": 3,
    "SKIRT": 3,
    "BOOTS": 3,
    "LOAFERS": 3,
    "CARDIGAN": 3,
    "BLOUSE": 3,
    "BUTTON_DOWN": 3,

    #FORMAL
    "BLAZER": 4,
    "TROUSERS": 4,
    "DRESS_SHOES": 4,
    "COAT": 4,
}