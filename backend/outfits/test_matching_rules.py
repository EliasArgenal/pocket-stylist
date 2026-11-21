from django.contrib.auth import get_user_model
from django.test import TestCase

from closet.models import ClothingItem
from .matching import suggest_outfits


def item(owner, category, color="black", item_type="", pattern=""):
    return ClothingItem.objects.create(
        owner=owner, category=category, color=color, image="test.jpg",
        item_type=item_type, pattern=pattern,
    )


class PatternAndFormalityTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("elias", "e@t.com", "pass")

    def count(self):
        return len(suggest_outfits(self.user, limit=None, seed=1))

    # ---- pattern
    def test_two_patterned_pieces_are_blocked(self):
        item(self.user, "TOP", "white", pattern="striped")
        item(self.user, "BOTTOM", "black", pattern="plaid")
        item(self.user, "SHOES", "black")
        self.assertEqual(self.count(), 0)

    def test_one_patterned_piece_is_fine(self):
        item(self.user, "TOP", "white", pattern="floral")
        item(self.user, "BOTTOM", "black", pattern="solid")
        item(self.user, "SHOES", "black", pattern="")
        self.assertEqual(self.count(), 1)

    def test_solid_and_blank_count_as_no_pattern(self):
        item(self.user, "TOP", "white", pattern="solid")
        item(self.user, "BOTTOM", "black", pattern="solid")
        item(self.user, "SHOES", "black", pattern="")
        self.assertEqual(self.count(), 1)

    def test_patterned_jacket_with_patterned_top_is_blocked_but_no_jacket_still_works(self):
        item(self.user, "TOP", "white", pattern="striped")
        item(self.user, "BOTTOM", "black")
        item(self.user, "SHOES", "black")
        item(self.user, "OUTERWEAR", "gray", pattern="plaid")
        outfits = suggest_outfits(self.user, limit=None, seed=1)
        self.assertEqual([len(o) for o in outfits], [3])  # the no-jacket version only

    # ---- formality
    def test_floral_blouse_trousers_dress_shoes_is_allowed(self):
        # blouse = 3, trousers = 4, dress shoes = 4: within 1 level, one pattern
        item(self.user, "TOP", "white", "BLOUSE", "floral")
        item(self.user, "BOTTOM", "black", "TROUSERS")
        item(self.user, "SHOES", "black", "DRESS_SHOES")
        self.assertEqual(self.count(), 1)

    def test_casual_tee_with_dress_shoes_is_blocked(self):
        item(self.user, "TOP", "white", "TEE")
        item(self.user, "BOTTOM", "black", "TROUSERS")
        item(self.user, "SHOES", "black", "DRESS_SHOES")
        self.assertEqual(self.count(), 0)  # tee 2 vs trousers/shoes 4

    def test_leggings_with_dress_shoes_is_blocked(self):
        item(self.user, "TOP", "white", "ATHLETIC_SHIRT")
        item(self.user, "BOTTOM", "black", "LEGGINGS")
        item(self.user, "SHOES", "black", "DRESS_SHOES")
        self.assertEqual(self.count(), 0)

    def test_one_level_apart_is_fine(self):
        item(self.user, "TOP", "white", "BUTTON_DOWN")   # 3
        item(self.user, "BOTTOM", "black", "JEANS")      # 2
        item(self.user, "SHOES", "black", "SNEAKERS")    # 2
        self.assertEqual(self.count(), 1)

    def test_untyped_items_fit_anything(self):
        item(self.user, "TOP", "white", "TEE")
        item(self.user, "BOTTOM", "black")               # no type
        item(self.user, "SHOES", "black", "SNEAKERS")
        self.assertEqual(self.count(), 1)

    def test_plain_neutrals_with_no_tags_still_match(self):
        item(self.user, "TOP", "white")
        item(self.user, "BOTTOM", "black")
        item(self.user, "SHOES", "black")
        self.assertEqual(self.count(), 1)

    def test_formal_jacket_only_goes_with_formal_outfits(self):
        item(self.user, "TOP", "white", "TEE")
        item(self.user, "BOTTOM", "black", "JEANS")
        item(self.user, "SHOES", "black", "SNEAKERS")
        item(self.user, "OUTERWEAR", "gray", "BLAZER")   # 4: too formal for a casual outfit
        outfits = suggest_outfits(self.user, limit=None, seed=1)
        self.assertEqual([len(o) for o in outfits], [3])

    def test_a_mixed_closet_still_has_outfits(self):
        # Rough copy of the demo closet: the rules must not wipe out suggestions.
        item(self.user, "TOP", "white", "TEE")
        item(self.user, "TOP", "gray", "HOODIE")
        item(self.user, "TOP", "white", "BUTTON_DOWN")
        item(self.user, "TOP", "white", "BLOUSE", "floral")
        item(self.user, "BOTTOM", "blue", "JEANS")
        item(self.user, "BOTTOM", "black", "TROUSERS")
        item(self.user, "BOTTOM", "navy", "CHINOS")
        item(self.user, "SHOES", "white", "SNEAKERS")
        item(self.user, "SHOES", "black", "DRESS_SHOES")
        item(self.user, "SHOES", "brown", "BOOTS")
        self.assertGreater(self.count(), 5)