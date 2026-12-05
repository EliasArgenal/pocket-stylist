"""Auth and ownership edges across the closet, outfits, and collections APIs.

Happy-path behavior for each feature lives in the other test modules. This
file is the cross-check: no token, a bad token, and user A versus user B.
"""

import unittest
from datetime import date, timedelta
from unittest.mock import patch

from django.utils import timezone
from django.test import TestCase
from rest_framework.test import APIClient

from closet.models import ClothingItem, TagEdit
from closet.testing import TempMediaMixin, rows, tiny_image, user_client
from outfits.models import Collection, Outfit, WearLog
from outfits.tests import make_item, make_outfit


ANONYMOUS_ENDPOINTS = (
    ("get", "/api/closet/items/"),
    ("post", "/api/closet/items/"),
    ("get", "/api/closet/items/1/"),
    ("post", "/api/closet/items/1/retag/"),
    ("post", "/api/closet/items/1/restore/"),
    ("post", "/api/closet/items/from_link/"),
    ("post", "/api/closet/items/demo/load/"),
    ("delete", "/api/closet/items/demo/clear/"),
    ("get", "/api/closet/tag_edits/"),
    ("get", "/api/outfits/"),
    ("post", "/api/outfits/"),
    ("get", "/api/outfits/1/"),
    ("get", "/api/outfits/suggest/"),
    ("get", "/api/outfits/best_next_buy/"),
    ("post", "/api/outfits/suggest_from_text/"),
    ("get", "/api/outfits/wear_log/"),
    ("delete", "/api/outfits/wear_log/1/"),
    ("get", "/api/collections/"),
    ("post", "/api/collections/"),
    ("get", "/api/collections/1/"),
    ("post", "/api/collections/1/add_outfit/"),
    ("get", "/api/collections/1/packing_list/"),
)


class AnonymousAccessTest(TestCase):
    def test_anonymous_requests_are_rejected_before_any_row_is_written(self):
        client = APIClient()
        for method, url in ANONYMOUS_ENDPOINTS:
            with self.subTest(method=method, url=url):
                # 401, not 404: a missing token must not reveal whether the id exists.
                res = getattr(client, method)(url, {}, format="json")
                self.assertEqual(res.status_code, 401)
        self.assertEqual(ClothingItem.all_objects.count(), 0)
        self.assertEqual(Outfit.objects.count(), 0)
        self.assertEqual(Collection.objects.count(), 0)
        self.assertEqual(WearLog.objects.count(), 0)

    def test_a_bad_token_and_a_bearer_token_are_rejected(self):
        bogus = APIClient()
        bogus.credentials(HTTP_AUTHORIZATION="Token this-is-not-a-real-token")
        self.assertEqual(bogus.get("/api/closet/items/").status_code, 401)

        bearer = APIClient()
        bearer.credentials(HTTP_AUTHORIZATION="Bearer this-is-not-a-real-token")
        self.assertEqual(bearer.get("/api/outfits/").status_code, 401)
        self.assertEqual(bearer.get("/api/collections/").status_code, 401)


class SessionLoginTest(TestCase):
    def test_a_django_session_can_read_that_users_closet(self):
        """SessionAuthentication is enabled next to tokens. GET needs no CSRF."""
        user_client("casey")
        client = APIClient()
        self.assertTrue(client.login(username="casey", password="pass"))
        res = client.get("/api/closet/items/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), [])


class OwnershipTest(TempMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        # Retag must not fall through to rembg/CLIP if an ownership check is wrong.
        tagger = patch("closet.views.tag_clothing_item")
        self.tag_item = tagger.start()
        self.addCleanup(tagger.stop)
        guard = patch(
            "closet.tagging._load_clip",
            side_effect=AssertionError("CLIP must stay offline"),
        )
        guard.start()
        self.addCleanup(guard.stop)

        self.user, self.client = user_client("casey")
        self.other, self.other_client = user_client("jamie")
        self.a_top = make_item(self.user, "TOP", "white", "TEE")
        self.b_top = make_item(self.other, "TOP", "red", "TEE")
        self.b_bottom = make_item(self.other, "BOTTOM", "black", "JEANS")
        self.b_shoes = make_item(self.other, "SHOES", "black", "SNEAKERS")
        self.b_outfit = make_outfit(
            self.other, [self.b_top, self.b_bottom, self.b_shoes], rating="UP",
        )
        self.b_log = WearLog.objects.create(
            owner=self.other, outfit=self.b_outfit, date=date(2026, 11, 10),
        )
        self.b_trip = Collection.objects.create(owner=self.other, name="Secret", days=4)
        self.b_trip.outfits.add(self.b_outfit)

    def test_each_token_sees_only_that_closet(self):
        mine = {row["id"] for row in self.client.get("/api/closet/items/").json()}
        theirs = {row["id"] for row in self.other_client.get("/api/closet/items/").json()}
        self.assertEqual(mine, {self.a_top.id})
        self.assertEqual(theirs, {self.b_top.id, self.b_bottom.id, self.b_shoes.id})

    def test_cannot_read_or_change_another_users_closet_item(self):
        url = f"/api/closet/items/{self.b_top.id}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.patch(url, {"color": "green"}, format="json").status_code, 404,
        )
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.client.post(f"{url}retag/").status_code, 404)
        self.assertEqual(self.client.post(f"{url}restore/").status_code, 404)
        self.tag_item.assert_not_called()
        self.b_top.refresh_from_db()
        self.assertEqual(self.b_top.color, "red")
        self.assertFalse(self.b_top.is_deleted)
        self.assertEqual(self.other_client.get(url).status_code, 200)

    def test_tag_edits_are_private(self):
        res = self.client.patch(
            f"/api/closet/items/{self.a_top.id}/", {"color": "navy"}, format="json",
        )
        self.assertEqual(res.status_code, 200, res.content)
        edits = rows(self.client.get("/api/closet/tag_edits/"))
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]["old_value"], "white")
        self.assertEqual(edits[0]["new_value"], "navy")
        self.assertEqual(rows(self.other_client.get("/api/closet/tag_edits/")), [])
        self.assertEqual(
            self.other_client.get(f"/api/closet/tag_edits/{edits[0]['id']}/").status_code,
            404,
        )
        self.assertEqual(TagEdit.objects.filter(owner=self.other).count(), 0)

    def test_cannot_read_or_change_another_users_outfit_or_wear_log(self):
        url = f"/api/outfits/{self.b_outfit.pk}/"
        self.assertEqual(rows(self.client.get("/api/outfits/")), [])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.patch(url, {"name": "stolen"}, format="json").status_code, 404,
        )
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.client.post(f"{url}wear/", {}, format="json").status_code, 404)
        self.b_outfit.refresh_from_db()
        self.assertEqual(self.b_outfit.name, "")
        self.assertFalse(self.b_outfit.removed)
        self.assertEqual(self.client.get("/api/outfits/wear_log/").json(), [])
        self.assertEqual(
            self.client.delete(f"/api/outfits/wear_log/{self.b_log.pk}/").status_code, 404,
        )
        self.assertTrue(WearLog.objects.filter(pk=self.b_log.pk).exists())
        self.assertEqual(WearLog.objects.filter(owner=self.user).count(), 0)

    def test_cannot_read_or_change_another_users_trip(self):
        url = f"/api/collections/{self.b_trip.pk}/"
        self.assertEqual(rows(self.client.get("/api/collections/")), [])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.patch(url, {"name": "stolen"}, format="json").status_code, 404,
        )
        self.assertEqual(self.client.get(f"{url}packing_list/").status_code, 404)
        self.assertEqual(
            self.client.post(f"{url}add_outfit/", {"outfit": self.b_outfit.pk}, format="json").status_code,
            404,
        )
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.b_trip.refresh_from_db()
        self.assertEqual(self.b_trip.name, "Secret")
        self.assertEqual(self.b_trip.outfits.count(), 1)

        mine = self.client.post("/api/collections/", {"name": "Mine", "days": 2}, format="json")
        self.assertEqual(mine.status_code, 201, mine.content)
        stolen = self.client.post(
            f"/api/collections/{mine.json()['id']}/add_outfit/",
            {"outfit": self.b_outfit.pk},
            format="json",
        )
        self.assertEqual(stolen.status_code, 404)
        self.assertEqual(Collection.objects.get(pk=mine.json()["id"]).outfits.count(), 0)

    def test_suggestions_and_next_buy_ignore_the_other_closet(self):
        # Casey owns one tee and nothing else, so there is no outfit to suggest
        # and no reason to recommend a purchase that only Jamie's clothes unlock.
        # Drop the tee so the closet is actually empty for this assertion.
        self.a_top.delete()
        empty = self.client.get("/api/outfits/suggest/", {"seed": 1})
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["total"], 0)
        self.assertEqual(empty.json()["outfits"], [])
        self.assertEqual(self.client.get("/api/outfits/best_next_buy/").json()["suggestions"], [])

        with patch("outfits.views.parse_outfit_request", return_value={
            "occasion": None, "datetime": None, "location": None,
        }), patch("outfits.views.resolve_forecast") as forecast:
            text = self.client.post(
                "/api/outfits/suggest_from_text/",
                {"message": "something casual"},
                format="json",
            )
        self.assertEqual(text.status_code, 200, text.content)
        self.assertEqual(text.json()["outfits"], [])
        forecast.assert_not_called()

        jamie = self.other_client.get("/api/outfits/suggest/", {"seed": 1})
        self.assertEqual(jamie.status_code, 200)
        self.assertGreaterEqual(jamie.json()["total"], 1)
        ids = {piece["id"] for outfit in jamie.json()["outfits"] for piece in outfit}
        self.assertTrue(ids)
        self.assertTrue(
            all(ClothingItem.objects.get(pk=pk).owner_id == self.other.id for pk in ids)
        )
        buy = self.other_client.get("/api/outfits/best_next_buy/")
        self.assertGreaterEqual(len(buy.json()["suggestions"]), 1)

    def test_creating_an_outfit_ignores_a_spoofed_owner(self):
        bottom = make_item(self.user, "BOTTOM", "black", "JEANS")
        shoes = make_item(self.user, "SHOES", "white", "SNEAKERS")
        res = self.client.post("/api/outfits/", {
            "owner": self.other.id,
            "items": [self.a_top.pk, bottom.pk, shoes.pk],
            "rating": "UP",
            "name": "Mine",
        }, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["owner"], self.user.id)
        self.assertFalse(Outfit.objects.filter(owner=self.other, name="Mine").exists())

    def test_a_recently_deleted_item_survives_someone_elses_list_and_can_be_restored(self):
        self.assertEqual(self.other_client.delete(f"/api/closet/items/{self.b_top.id}/").status_code, 204)
        self.assertEqual(self.client.get("/api/closet/items/").status_code, 200)
        self.assertEqual(
            self.client.post(f"/api/closet/items/{self.b_top.id}/restore/").status_code, 404,
        )
        restored = self.other_client.post(f"/api/closet/items/{self.b_top.id}/restore/")
        self.assertEqual(restored.status_code, 200, restored.content)
        self.assertEqual(restored.json()["id"], self.b_top.id)
        self.assertIn(
            self.b_top.id,
            {row["id"] for row in self.other_client.get("/api/closet/items/").json()},
        )

    def test_clearing_demo_items_does_not_remove_the_other_users_copies(self):
        self.b_top.is_demo = True
        self.b_top.save(update_fields=["is_demo"])
        res = self.client.delete("/api/closet/items/demo/clear/")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(ClothingItem.objects.filter(pk=self.b_top.pk).exists())

    @unittest.expectedFailure
    def test_cannot_save_an_outfit_built_from_someone_elses_clothes(self):
        """Bug: socks are checked for ownership, items are not.

        POST /api/outfits/ accepts another user's clothing ids, and the
        saved outfit then returns their photos in item_details.
        """
        bottom = make_item(self.user, "BOTTOM", "black", "JEANS")
        shoes = make_item(self.user, "SHOES", "white", "SNEAKERS")
        res = self.client.post("/api/outfits/", {
            "items": [self.b_top.pk, bottom.pk, shoes.pk],
            "rating": "UP",
        }, format="json")
        self.assertEqual(res.status_code, 400, res.content)
        self.assertFalse(
            Outfit.objects.filter(owner=self.user, items=self.b_top).exists()
        )

    @unittest.expectedFailure
    def test_cannot_patch_someone_elses_clothes_into_an_outfit(self):
        """Same hole as test_cannot_save_an_outfit_built_from_someone_elses_clothes, on update."""
        bottom = make_item(self.user, "BOTTOM", "black", "JEANS")
        shoes = make_item(self.user, "SHOES", "white", "SNEAKERS")
        outfit = make_outfit(self.user, [self.a_top, bottom, shoes], rating="UP")
        res = self.client.patch(f"/api/outfits/{outfit.pk}/", {
            "items": [self.b_top.pk, bottom.pk, shoes.pk],
        }, format="json")
        self.assertEqual(res.status_code, 400, res.content)
        self.assertNotIn(self.b_top.pk, set(outfit.items.values_list("id", flat=True)))

    @unittest.expectedFailure
    def test_listing_my_closet_does_not_purge_someone_elses_deleted_items(self):
        """Bug: GET /api/closet/items/ hard-deletes every user's soft-deleted
        rows once they are a minute old, including the image files.

        The undo window is per item, but the purge is not limited to the
        person who asked for the list. ``purge_deleted_items`` is the
        command that should own that cleanup.
        """
        doomed = ClothingItem.objects.create(
            owner=self.other, category="TOP", color="blue", image=tiny_image("doomed.png"),
        )
        doomed.is_deleted = True
        doomed.deleted_at = timezone.now() - timedelta(minutes=2)
        doomed.save(update_fields=["is_deleted", "deleted_at"])

        self.assertEqual(self.client.get("/api/closet/items/").status_code, 200)
        self.assertTrue(ClothingItem.all_objects.filter(pk=doomed.pk).exists())
