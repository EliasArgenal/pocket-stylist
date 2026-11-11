from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from closet.models import ClothingItem
import time

from .matching import best_next_buy, best_next_buy_slow, suggest_outfits
from .models import Outfit


def make_item(owner, category, color):
    # `image` is just a path string here; these tests never open the file.
    return ClothingItem.objects.create(owner=owner, category=category, color=color, image="test.jpg")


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

    def test_missing_shoes_is_the_top_suggestion(self):
        # 2 tops + 2 bottoms but no shoes: any pair of shoes unlocks 4 outfits.
        make_item(self.user, "TOP", "white")
        make_item(self.user, "TOP", "black")
        make_item(self.user, "BOTTOM", "black")
        make_item(self.user, "BOTTOM", "navy")
        best = best_next_buy(self.user)
        self.assertTrue(best)
        self.assertEqual(best[0]["category"], "SHOES")
        self.assertEqual(best[0]["new_outfits"], 4)

    def test_empty_closet_returns_nothing(self):
        self.assertEqual(best_next_buy(self.user), [])

    def test_endpoint(self):
        make_item(self.user, "TOP", "white")
        make_item(self.user, "BOTTOM", "black")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")
        res = client.get("/api/outfits/best_next_buy/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["suggestions"][0]["category"], "SHOES")


class BestNextBuySpeedupTest(TestCase):
    """The fast version must give exactly the same answer as the v1 brute force."""

    def setUp(self):
        self.user = get_user_model().objects.create_user("elias", "e@t.com", "pass")

    def _assert_same(self):
        # top_n large enough to compare every candidate, not just the top 3
        fast = best_next_buy(self.user, top_n=100)
        slow = best_next_buy_slow(self.user, top_n=100)
        key = lambda r: (r["category"], r["color"])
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
        best_next_buy_slow(self.user, top_n=100)
        slow_time = time.perf_counter() - start
        start = time.perf_counter()
        best_next_buy(self.user, top_n=100)
        fast_time = time.perf_counter() - start
        print(f"\nBest next buy, 26-item closet: slow {slow_time:.2f}s, fast {fast_time:.2f}s")

        self._assert_same()
        self.assertLess(fast_time, slow_time)
