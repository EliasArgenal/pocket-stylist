from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from closet.models import ClothingItem
import time

from .matching import best_next_buy, best_next_buy_candidates, best_next_buy_slow, suggest_outfits
from .models import Outfit


def make_item(owner, category, color, item_type="", pattern=""):
    # `image` is just a path string here; these tests never open the file.
    return ClothingItem.objects.create(owner=owner, category=category, color=color, image="test.jpg",
                                       item_type=item_type, pattern=pattern)


def make_outfit(owner, items, rating="", removed=False):
    outfit = Outfit.objects.create(owner=owner, rating=rating, removed=removed)
    outfit.items.set(items)
    return outfit


class OutfitHidingAndLearningTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("elias", "e@t.com", "pass")
        self.top = make_item(self.user, "TOP", "white")
        self.bottom = make_item(self.user, "BOTTOM", "black")
        self.shoes = make_item(self.user, "SHOES", "black")

    def _suggestions(self):
        return suggest_outfits(self.user, limit=None, seed=1)

    def test_removed_outfit_is_never_suggested(self):
        self.assertEqual(len(self._suggestions()), 1)
        make_outfit(self.user, [self.top, self.bottom, self.shoes], rating="DOWN", removed=True)
        self.assertEqual(self._suggestions(), [])

    def test_removed_outfit_not_in_list_but_row_kept(self):
        outfit = make_outfit(self.user, [self.top, self.bottom, self.shoes], rating="DOWN", removed=True)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")
        res = client.get("/api/outfits/")
        data = res.json()
        rows = data["results"] if isinstance(data, dict) else data
        self.assertEqual(rows, [])
        self.assertTrue(Outfit.objects.filter(pk=outfit.pk).exists())

    def test_delete_of_thumbs_down_outfit_soft_removes(self):
        outfit = make_outfit(self.user, [self.top, self.bottom, self.shoes], rating="DOWN")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")
        self.assertEqual(client.delete(f"/api/outfits/{outfit.pk}/").status_code, 204)
        outfit.refresh_from_db()
        self.assertTrue(outfit.removed)
        self.assertEqual(self._suggestions(), [])

    def test_three_dislikes_of_same_color_combo_push_it_down(self):
        # Two white+black combos (A and B) and one blue+black combo (C).
        top_b = make_item(self.user, "TOP", "white")
        top_c = make_item(self.user, "TOP", "blue")
        # Dislike 3 OTHER outfits that have the white+black color combo.
        for t in (self.top, top_b):
            for _ in range(2):
                make_outfit(self.user, [t, self.bottom, self.shoes], rating="DOWN", removed=False)
        # That's 4 dislikes for "black+white" -> every unrated white+black
        # combo should now rank below the unrated blue one.
        # (exact combos rated DOWN go last, so check with a fresh unrated combo)
        shoes_b = make_item(self.user, "SHOES", "black")
        results = suggest_outfits(self.user, limit=None, seed=1)
        keys = [{i.color for i in o} for o in results]
        blue_index = next(i for i, k in enumerate(keys) if "blue" in k)
        white_black = [i for i, k in enumerate(keys) if k == {"white", "black"}]
        self.assertTrue(white_black)
        self.assertTrue(all(blue_index < i for i in white_black))
        self.assertIsNotNone(shoes_b)

    def test_two_dislikes_do_not_change_ranking(self):
        make_outfit(self.user, [self.top, self.bottom, self.shoes], rating="DOWN")
        make_outfit(self.user, [self.top, self.bottom, self.shoes], rating="DOWN")
        # still suggested (only down-ranked as an exact thumbs-down), not hidden
        self.assertEqual(len(self._suggestions()), 1)


class BestNextBuyTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("elias", "e@t.com", "pass")

    def full_closet(self):
        for cat, color in [("TOP", "white"), ("TOP", "black"), ("BOTTOM", "black"), ("BOTTOM", "navy"),
                           ("SHOES", "black"), ("SHOES", "white"), ("OUTERWEAR", "navy")]:
            make_item(self.user, cat, color)

    def test_missing_shoes_is_the_only_suggestion(self):
        # 2 tops + 2 bottoms but no shoes: a pair of shoes unlocks 4 outfits,
        # and nothing else can unlock anything without shoes.
        make_item(self.user, "TOP", "white")
        make_item(self.user, "TOP", "black")
        make_item(self.user, "BOTTOM", "black")
        make_item(self.user, "BOTTOM", "navy")
        best = best_next_buy(self.user, seed=1)
        self.assertEqual([b["category"] for b in best], ["SHOES"])
        self.assertEqual(best[0]["new_outfits"], 4)
        self.assertIn(best[0]["item_type"], {"SNEAKERS", "DRESS_SHOES", "BOOTS", "SANDALS", "LOAFERS"})

    def test_empty_closet_returns_nothing(self):
        self.assertEqual(best_next_buy(self.user), [])

    def test_one_suggestion_per_category(self):
        self.full_closet()
        best = best_next_buy(self.user, seed=1)
        self.assertEqual([b["category"] for b in best], ["TOP", "BOTTOM", "SHOES", "OUTERWEAR"])
        for b in best:
            self.assertTrue(b["item_type"])
            self.assertGreater(b["new_outfits"], 0)

    def test_never_suggests_something_already_owned(self):
        make_item(self.user, "TOP", "white", "TEE")
        make_item(self.user, "BOTTOM", "black", "JEANS")
        make_item(self.user, "SHOES", "white", "SNEAKERS")
        pairs = {(c["item_type"], c["color"]) for c in best_next_buy_candidates(self.user)}
        self.assertNotIn(("SNEAKERS", "white"), pairs)   # owned
        self.assertIn(("SNEAKERS", "black"), pairs)      # same type, new color is fine

    def test_formality_rules_apply_to_candidates(self):
        make_item(self.user, "TOP", "white", "TEE")       # casual (2)
        make_item(self.user, "BOTTOM", "black", "JEANS")  # casual (2)
        shoe_types = {c["item_type"] for c in best_next_buy_candidates(self.user) if c["category"] == "SHOES"}
        self.assertIn("SNEAKERS", shoe_types)
        self.assertNotIn("DRESS_SHOES", shoe_types)       # formal (4): would clash

    def test_pick_is_a_best_candidate_and_repeatable(self):
        self.full_closet()
        candidates = best_next_buy_candidates(self.user)
        first = best_next_buy(self.user, seed=7)
        self.assertEqual(first, best_next_buy(self.user, seed=7))
        for pick in first:
            most = max(c["new_outfits"] for c in candidates if c["category"] == pick["category"])
            self.assertEqual(pick["new_outfits"], most)

    def test_endpoint(self):
        make_item(self.user, "TOP", "white")
        make_item(self.user, "BOTTOM", "black")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")
        res = client.get("/api/outfits/best_next_buy/")
        self.assertEqual(res.status_code, 200)
        first = res.json()["suggestions"][0]
        self.assertEqual(first["category"], "SHOES")
        self.assertTrue(first["item_type"])


class BestNextBuySpeedupTest(TestCase):
    """The fast version must give exactly the same answer as the brute force."""

    def setUp(self):
        self.user = get_user_model().objects.create_user("elias", "e@t.com", "pass")

    def _assert_same(self):
        fast = best_next_buy_candidates(self.user)
        slow = best_next_buy_slow(self.user)
        key = lambda r: (r["category"], r["item_type"], r["color"])
        self.assertEqual(sorted(fast, key=key), sorted(slow, key=key))
        return fast

    def test_small_closet(self):
        make_item(self.user, "TOP", "white")
        make_item(self.user, "BOTTOM", "black")
        make_item(self.user, "SHOES", "red")
        self._assert_same()

    def test_with_outerwear(self):
        for cat, color in [("TOP", "white"), ("TOP", "blue"), ("BOTTOM", "black"),
                           ("SHOES", "black"), ("OUTERWEAR", "navy")]:
            make_item(self.user, cat, color)
        self._assert_same()

    def test_with_types_and_patterns(self):
        make_item(self.user, "TOP", "white", "TEE", "striped")
        make_item(self.user, "TOP", "gray", "BUTTON_DOWN")
        make_item(self.user, "BOTTOM", "black", "CHINOS")
        make_item(self.user, "SHOES", "brown", "BOOTS")
        make_item(self.user, "OUTERWEAR", "navy", "BLAZER")
        self._assert_same()

    def test_missing_category(self):
        make_item(self.user, "TOP", "white")
        make_item(self.user, "BOTTOM", "black")
        self._assert_same()

    def test_big_closet_same_answer_and_faster(self):
        colors = ["white", "black", "gray", "red", "green", "blue", "beige", "navy"]
        for cat in ("TOP", "BOTTOM", "SHOES"):
            for c in colors:
                make_item(self.user, cat, c)  # 24 items
        make_item(self.user, "OUTERWEAR", "black")
        make_item(self.user, "OUTERWEAR", "navy")

        start = time.perf_counter()
        best_next_buy_slow(self.user)
        slow_time = time.perf_counter() - start
        start = time.perf_counter()
        best_next_buy_candidates(self.user)
        fast_time = time.perf_counter() - start
        print(f"\nBest next buy, 26-item closet: slow {slow_time:.2f}s, fast {fast_time:.2f}s")

        self._assert_same()
        self.assertLess(fast_time, slow_time)