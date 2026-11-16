from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import Collection
from .tests import make_item, make_outfit


class CollectionTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("elias", "e@t.com", "pass")
        self.other = User.objects.create_user("other", "o@t.com", "pass")
        top = make_item(self.user, "TOP", "white")
        bottom = make_item(self.user, "BOTTOM", "black")
        shoes = make_item(self.user, "SHOES", "black")
        self.outfits = [
            make_outfit(self.user, [top, bottom], rating="UP"),
            make_outfit(self.user, [top, bottom, shoes], rating="UP"),
            make_outfit(self.user, [bottom, shoes], rating="UP"),
        ]
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")

    def create(self, name="Cancun", days=5):
        return self.client.post("/api/collections/", {"name": name, "days": days}, format="json")

    def add(self, cid, outfit):
        return self.client.post(f"/api/collections/{cid}/add_outfit/", {"outfit": outfit.pk}, format="json")

    def test_create_add_three_and_get_trip(self):
        res = self.create()
        self.assertEqual(res.status_code, 201)
        cid = res.json()["id"]
        for outfit in self.outfits:
            self.assertEqual(self.add(cid, outfit).status_code, 200)
        data = self.client.get(f"/api/collections/{cid}/").json()
        self.assertEqual(data["name"], "Cancun")
        self.assertEqual(data["days"], 5)
        self.assertEqual(sorted(data["outfits"]), sorted(o.pk for o in self.outfits))
        self.assertEqual(len(data["outfit_details"]), 3)

    def test_adding_same_outfit_twice_does_not_duplicate(self):
        cid = self.create().json()["id"]
        self.add(cid, self.outfits[0])
        self.add(cid, self.outfits[0])
        self.assertEqual(Collection.objects.get(pk=cid).outfits.count(), 1)

    def test_remove_outfit(self):
        cid = self.create().json()["id"]
        self.add(cid, self.outfits[0])
        res = self.client.post(f"/api/collections/{cid}/remove_outfit/",
                               {"outfit": self.outfits[0].pk}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["outfits"], [])

    def test_validation(self):
        self.assertEqual(self.create(days=0).status_code, 400)
        self.assertEqual(self.create(name="   ").status_code, 400)
        cid = self.create().json()["id"]
        res = self.client.post(f"/api/collections/{cid}/add_outfit/", {}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_update_and_delete(self):
        cid = self.create().json()["id"]
        res = self.client.patch(f"/api/collections/{cid}/", {"days": 7}, format="json")
        self.assertEqual(res.json()["days"], 7)
        self.assertEqual(self.client.delete(f"/api/collections/{cid}/").status_code, 204)
        self.assertEqual(Collection.objects.count(), 0)

    def test_owner_scoped(self):
        theirs = make_outfit(self.other, [make_item(self.other, "TOP", "red")], rating="UP")
        trip = Collection.objects.create(owner=self.other, name="Secret", days=3)
        mine = self.create().json()["id"]
        self.assertEqual(self.add(mine, theirs).status_code, 404)  # can't add someone else's outfit
        self.assertEqual(self.client.get(f"/api/collections/{trip.pk}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/collections/{trip.pk}/").status_code, 404)
        ids = [c["id"] for c in self.client.get("/api/collections/").json()["results"]]
        self.assertEqual(ids, [mine])