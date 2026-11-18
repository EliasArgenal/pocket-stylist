from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .matching import suggest_outfits
from .models import Outfit, WearLog
from .tests import make_item, make_outfit


class SocksTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("elias", "e@t.com", "pass")
        self.other = User.objects.create_user("other", "o@t.com", "pass")
        self.top = make_item(self.user, "TOP", "white")
        self.bottom = make_item(self.user, "BOTTOM", "black")
        self.shoes = make_item(self.user, "SHOES", "black")
        self.socks = make_item(self.user, "SOCKS", "white")
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")

    def save_outfit(self, **extra):
        body = {"items": [self.top.pk, self.bottom.pk, self.shoes.pk], "rating": "UP", **extra}
        return self.client.post("/api/outfits/", body, format="json")

    def test_save_outfit_with_socks_returns_sock_details(self):
        res = self.save_outfit(socks=self.socks.pk)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["socks"], self.socks.pk)
        self.assertEqual(data["socks_details"]["id"], self.socks.pk)
        self.assertEqual(data["socks_details"]["category"], "SOCKS")

    def test_socks_are_optional(self):
        res = self.save_outfit()
        self.assertEqual(res.status_code, 201)
        self.assertIsNone(res.json()["socks"])
        self.assertIsNone(res.json()["socks_details"])

    def test_patch_sets_and_clears_socks(self):
        outfit_id = self.save_outfit().json()["id"]
        res = self.client.patch(f"/api/outfits/{outfit_id}/", {"socks": self.socks.pk}, format="json")
        self.assertEqual(res.json()["socks_details"]["id"], self.socks.pk)
        res = self.client.patch(f"/api/outfits/{outfit_id}/", {"socks": None}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json()["socks"])

    def test_must_be_a_sock(self):
        self.assertEqual(self.save_outfit(socks=self.top.pk).status_code, 400)

    def test_must_be_your_own_sock(self):
        theirs = make_item(self.other, "SOCKS", "black")
        self.assertEqual(self.save_outfit(socks=theirs.pk).status_code, 400)

    def test_socks_show_up_in_wear_log_entries(self):
        outfit_id = self.save_outfit(socks=self.socks.pk).json()["id"]
        res = self.client.post(f"/api/outfits/{outfit_id}/wear/", {"date": "2026-11-10"}, format="json")
        self.assertEqual(res.json()["outfit_details"]["socks_details"]["id"], self.socks.pk)
        listed = self.client.get("/api/outfits/wear_log/?month=2026-11").json()
        self.assertEqual(listed[0]["outfit_details"]["socks_details"]["id"], self.socks.pk)

    def test_many_socks_do_not_create_more_outfits(self):
        before = suggest_outfits(self.user, limit=None, seed=1)
        for color in ["black", "gray", "white", "navy", "red"]:
            make_item(self.user, "SOCKS", color)
        after = suggest_outfits(self.user, limit=None, seed=1)
        self.assertEqual(len(before), 1)
        self.assertEqual(len(after), 1)
        self.assertTrue(all(i.category != "SOCKS" for outfit in after for i in outfit))


class RecentlyWornTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("elias", "e@t.com", "pass")
        self.top_a = make_item(self.user, "TOP", "white")
        self.top_b = make_item(self.user, "TOP", "gray")
        self.bottom = make_item(self.user, "BOTTOM", "black")
        self.shoes = make_item(self.user, "SHOES", "black")
        self.outfit_a = make_outfit(self.user, [self.top_a, self.bottom, self.shoes])

    def wear(self, outfit, days_ago):
        from datetime import timedelta
        from django.utils import timezone
        return WearLog.objects.create(
            owner=self.user, outfit=outfit, date=timezone.localdate() - timedelta(days=days_ago)
        )

    def ids(self, seed):
        return [frozenset(i.id for i in o) for o in suggest_outfits(self.user, limit=None, seed=seed)]

    def test_worn_yesterday_drops_to_the_bottom_but_is_not_hidden(self):
        self.wear(self.outfit_a, 1)
        a = frozenset([self.top_a.id, self.bottom.id, self.shoes.id])
        for seed in range(8):  # holds for any shuffle
            order = self.ids(seed)
            self.assertEqual(len(order), 2)
            self.assertEqual(order[-1], a)

    def test_worn_long_ago_is_not_pushed_down(self):
        self.wear(self.outfit_a, 5)
        a = frozenset([self.top_a.id, self.bottom.id, self.shoes.id])
        positions = {self.ids(seed).index(a) for seed in range(30)}
        self.assertEqual(positions, {0, 1})  # still shuffles freely

    def test_thumbs_up_outfit_worn_recently_ranks_below_unrated(self):
        self.outfit_a.rating = "UP"
        self.outfit_a.save()
        self.wear(self.outfit_a, 0)
        a = frozenset([self.top_a.id, self.bottom.id, self.shoes.id])
        for seed in range(8):
            self.assertEqual(self.ids(seed)[-1], a)

    def test_removed_outfits_stay_hidden_and_thumbs_up_still_first(self):
        # An un-worn thumbs-up outfit still beats everything.
        self.outfit_a.rating = "UP"
        self.outfit_a.save()
        top_c = make_item(self.user, "TOP", "navy")
        make_outfit(self.user, [top_c, self.bottom, self.shoes], rating="DOWN", removed=True)
        order = self.ids(1)
        self.assertEqual(len(order), 2)  # navy outfit stays hidden
        self.assertEqual(order[0], frozenset([self.top_a.id, self.bottom.id, self.shoes.id]))
