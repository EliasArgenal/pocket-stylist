from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import Collection
from .tests import make_item, make_outfit


class PackingListTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("elias", "e@t.com", "pass")
        self.other = User.objects.create_user("other", "o@t.com", "pass")
        self.tops = [make_item(self.user, "TOP", c) for c in ["white", "gray", "navy"]]
        self.bottom = make_item(self.user, "BOTTOM", "black")
        self.shoes = make_item(self.user, "SHOES", "black")
        self.socks = make_item(self.user, "SOCKS", "white")
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")
        self.trip = Collection.objects.create(owner=self.user, name="Cancun", days=5)

    def packing(self, trip=None):
        trip = trip or self.trip
        return self.client.get(f"/api/collections/{trip.pk}/packing_list/")

    def groups(self, data):
        return {g["category"]: g["items"] for g in data["groups"]}

    def test_shared_shoes_listed_once_with_count_three(self):
        for top in self.tops:
            outfit = make_outfit(self.user, [top, self.bottom, self.shoes], rating="UP")
            self.trip.outfits.add(outfit)
        res = self.packing()
        self.assertEqual(res.status_code, 200)
        data = res.json()
        groups = self.groups(data)
        self.assertEqual(len(groups["SHOES"]), 1)
        self.assertEqual(groups["SHOES"][0]["used_in"], 3)
        self.assertEqual(groups["SHOES"][0]["item"]["id"], self.shoes.pk)
        self.assertEqual(groups["BOTTOM"][0]["used_in"], 3)
        self.assertEqual(len(groups["TOP"]), 3)
        self.assertTrue(all(row["used_in"] == 1 for row in groups["TOP"]))
        self.assertEqual(data["total_items"], 5)  # 3 tops + 1 bottom + 1 shoes
        self.assertEqual(data["outfit_count"], 3)
        self.assertEqual(data["days"], 5)

    def test_chosen_socks_are_included_and_counted(self):
        for top in self.tops[:2]:
            outfit = make_outfit(self.user, [top, self.bottom, self.shoes], rating="UP")
            outfit.socks = self.socks
            outfit.save()
            self.trip.outfits.add(outfit)
        third = make_outfit(self.user, [self.tops[2], self.bottom, self.shoes], rating="UP")
        self.trip.outfits.add(third)  # no socks chosen
        data = self.packing().json()
        socks = self.groups(data)["SOCKS"]
        self.assertEqual(len(socks), 1)
        self.assertEqual(socks[0]["used_in"], 2)
        self.assertEqual(data["total_items"], 6)

    def test_empty_trip(self):
        data = self.packing().json()
        self.assertEqual(data["groups"], [])
        self.assertEqual(data["total_items"], 0)

    def test_groups_come_in_a_fixed_order(self):
        outfit = make_outfit(self.user, [self.tops[0], self.bottom, self.shoes], rating="UP")
        outfit.socks = self.socks
        outfit.save()
        self.trip.outfits.add(outfit)
        cats = [g["category"] for g in self.packing().json()["groups"]]
        self.assertEqual(cats, ["TOP", "BOTTOM", "SHOES", "SOCKS"])

    def test_other_users_trip_is_404(self):
        theirs = Collection.objects.create(owner=self.other, name="Secret", days=2)
        self.assertEqual(self.packing(theirs).status_code, 404)
