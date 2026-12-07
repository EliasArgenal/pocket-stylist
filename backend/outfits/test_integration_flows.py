"""End-to-end flows a person can actually walk in the app.

Each test chains the HTTP endpoints in order instead of calling the matching
helpers directly. Background removal and CLIP are patched out: the flows send
category, color, and type themselves, which is the "I'll fill this in" path
on the upload screen. ``_load_clip`` is guarded so a missed patch fails
instead of downloading a model.
"""

import base64
import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from PIL import Image

from closet.models import ClothingItem, TagEdit
from closet.testing import TempMediaMixin, rows, tiny_image, user_client
from outfits.models import Outfit
from outfits.text_request import LLMError


def _guard_clip():
    patcher = patch(
        "closet.tagging._load_clip",
        side_effect=AssertionError("CLIP must stay offline"),
    )
    patcher.start()
    return patcher


class ClosetToTripFlowTest(TempMediaMixin, TestCase):
    """Empty account -> closet -> suggestions -> saved outfit -> trip."""

    def setUp(self):
        super().setUp()
        tagger = patch("closet.views.tag_clothing_item")
        self.tag_item = tagger.start()
        self.addCleanup(tagger.stop)
        self.addCleanup(_guard_clip().stop)
        # The product has no register/login route. The React app sends the
        # DRF token created here (see VITE_API_TOKEN).
        self.user, self.client = user_client("casey")

    def upload(self, *, category, item_type, color, pattern="solid"):
        res = self.client.post("/api/closet/items/", {
            "image": tiny_image(f"{category}-{color}.png"),
            "category": category,
            "item_type": item_type,
            "color": color,
            "pattern": pattern,
        }, format="multipart")
        self.assertEqual(res.status_code, 201, res.content)
        body = res.json()
        self.assertEqual(body["owner"], self.user.id)
        self.assertEqual(body["category"], category)
        self.assertEqual(body["color"], color)
        return body

    def test_from_a_token_to_a_packed_trip_and_a_next_buy(self):
        top = self.upload(category="TOP", item_type="TEE", color="white")
        bottom = self.upload(category="BOTTOM", item_type="JEANS", color="black")
        shoes = self.upload(category="SHOES", item_type="SNEAKERS", color="white")
        socks = self.upload(category="SOCKS", item_type="SOCKS", color="white")
        self.assertEqual(self.tag_item.call_count, 4)
        closet_ids = {row["id"] for row in self.client.get("/api/closet/items/").json()}
        self.assertEqual(closet_ids, {top["id"], bottom["id"], shoes["id"], socks["id"]})

        suggested = self.client.get("/api/outfits/suggest/", {"seed": 1})
        self.assertEqual(suggested.status_code, 200, suggested.content)
        page = suggested.json()
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["page"], 1)
        self.assertIsNone(page["weather"])
        pieces = page["outfits"][0]
        self.assertEqual([p["category"] for p in pieces], ["TOP", "BOTTOM", "SHOES"])
        self.assertEqual({p["id"] for p in pieces}, {top["id"], bottom["id"], shoes["id"]})

        liked = self.client.post("/api/outfits/", {
            "items": [top["id"], bottom["id"], shoes["id"]],
            "socks": socks["id"],
            "name": "Saturday errands",
            "occasion": "CASUAL",
            "weather_context": "72F, sunny",
            "rating": "UP",
        }, format="json")
        self.assertEqual(liked.status_code, 201, liked.content)
        self.assertFalse(liked.json()["prompt_removal"])
        self.assertEqual(liked.json()["socks_details"]["id"], socks["id"])
        self.assertEqual(liked.json()["color_combo"], "black+white")
        up_id = liked.json()["id"]

        disliked = self.client.post("/api/outfits/", {
            "items": [top["id"], bottom["id"], shoes["id"]],
            "rating": "DOWN",
        }, format="json")
        self.assertEqual(disliked.status_code, 201, disliked.content)
        self.assertTrue(disliked.json()["prompt_removal"])
        down_id = disliked.json()["id"]
        self.assertEqual(
            [row["id"] for row in rows(self.client.get("/api/outfits/", {"rating": "DOWN"}))],
            [down_id],
        )

        today = timezone.localdate()
        worn = self.client.post(
            f"/api/outfits/{up_id}/wear/", {"date": today.isoformat()}, format="json",
        )
        self.assertEqual(worn.status_code, 201, worn.content)
        log = self.client.get("/api/outfits/wear_log/", {"month": today.strftime("%Y-%m")}).json()
        self.assertEqual([entry["outfit"] for entry in log], [up_id])
        self.assertEqual(log[0]["outfit_details"]["socks"], socks["id"])
        self.assertEqual(log[0]["outfit_details"]["name"], "Saturday errands")

        removed = self.client.patch(f"/api/outfits/{down_id}/", {
            "removed": True,
            "dislike_reason": "too matchy",
        }, format="json")
        self.assertEqual(removed.status_code, 200, removed.content)
        self.assertTrue(removed.json()["removed"])
        self.assertEqual(removed.json()["dislike_reason"], "too matchy")
        self.assertIsNotNone(removed.json()["removed_at"])
        # The thumbs-down copy leaves the saved list, and that exact
        # combination is no longer offered. The thumbs-up copy stays.
        self.assertEqual(rows(self.client.get("/api/outfits/", {"rating": "DOWN"})), [])
        self.assertEqual(
            [row["id"] for row in rows(self.client.get("/api/outfits/", {"rating": "UP"}))],
            [up_id],
        )
        self.assertEqual(self.client.get("/api/outfits/suggest/", {"seed": 1}).json()["total"], 0)
        self.assertEqual(self.client.get(f"/api/outfits/{down_id}/").status_code, 200)

        trip = self.client.post(
            "/api/collections/", {"name": "Austin weekend", "days": 3}, format="json",
        )
        self.assertEqual(trip.status_code, 201, trip.content)
        cid = trip.json()["id"]
        added = self.client.post(
            f"/api/collections/{cid}/add_outfit/", {"outfit": up_id}, format="json",
        )
        self.assertEqual(added.status_code, 200, added.content)
        self.assertEqual(added.json()["outfits"], [up_id])
        self.assertEqual(added.json()["outfit_details"][0]["socks"], socks["id"])
        # A removed outfit cannot be packed.
        self.assertEqual(
            self.client.post(
                f"/api/collections/{cid}/add_outfit/", {"outfit": down_id}, format="json",
            ).status_code,
            404,
        )

        packing = self.client.get(f"/api/collections/{cid}/packing_list/")
        self.assertEqual(packing.status_code, 200, packing.content)
        packed = packing.json()
        self.assertEqual(packed["name"], "Austin weekend")
        self.assertEqual(packed["days"], 3)
        self.assertEqual(packed["outfit_count"], 1)
        self.assertEqual(packed["total_items"], 4)
        self.assertEqual(
            [group["category"] for group in packed["groups"]],
            ["TOP", "BOTTOM", "SHOES", "SOCKS"],
        )
        self.assertTrue(all(row["used_in"] == 1 for group in packed["groups"] for row in group["items"]))

        buy = self.client.get("/api/outfits/best_next_buy/")
        self.assertEqual(buy.status_code, 200, buy.content)
        suggestions = buy.json()["suggestions"]
        order = ["TOP", "BOTTOM", "SHOES", "OUTERWEAR"]
        categories = [s["category"] for s in suggestions]
        self.assertEqual(categories, [c for c in order if c in categories])
        self.assertGreaterEqual(len(categories), 1)
        self.assertEqual(len(categories), len(set(categories)))
        owned = {("TEE", "white"), ("JEANS", "black"), ("SNEAKERS", "white")}
        for suggestion in suggestions:
            self.assertGreater(suggestion["new_outfits"], 0)
            self.assertTrue(suggestion["item_type"])
            self.assertNotIn((suggestion["item_type"], suggestion["color"]), owned)

    def test_plain_text_request_filters_on_the_parsed_occasion_and_weather(self):
        top = self.upload(category="TOP", item_type="TEE", color="white")
        bottom = self.upload(category="BOTTOM", item_type="JEANS", color="black")
        shoes = self.upload(category="SHOES", item_type="SNEAKERS", color="white")
        for item_id in (top["id"], bottom["id"], shoes["id"]):
            res = self.client.patch(f"/api/closet/items/{item_id}/", {
                "occasions": ["FORMAL"],
                "weather_bands": ["COLD"],
            }, format="json")
            self.assertEqual(res.status_code, 200, res.content)

        when = datetime(2026, 6, 15, 19, 0)

        def ask(occasion, band, note):
            with patch("outfits.views.parse_outfit_request", return_value={
                "occasion": occasion, "datetime": when, "location": "Austin",
            }), patch("outfits.views.resolve_forecast", return_value={
                "band": band, "location": "Austin, TX", "note": note,
            }) as forecast:
                res = self.client.post(
                    "/api/outfits/suggest_from_text/",
                    {"message": "dinner in Austin tomorrow at 7"},
                    format="json",
                )
            forecast.assert_called_once()
            self.assertEqual(res.status_code, 200, res.content)
            return res.json()

        too_hot = ask("FORMAL", "HOT", "too hot for these layers")
        self.assertEqual(too_hot["outfits"], [])
        self.assertEqual(too_hot["occasion"], "FORMAL")
        self.assertEqual(too_hot["weather_band"], "HOT")
        self.assertEqual(too_hot["location"], "Austin, TX")
        self.assertEqual(too_hot["weather_note"], "too hot for these layers")
        self.assertEqual(too_hot["datetime"], "2026-06-15T19:00:00")

        cold_formal = ask("FORMAL", "COLD", None)
        self.assertEqual(len(cold_formal["outfits"]), 1)
        self.assertEqual(
            {p["id"] for p in cold_formal["outfits"][0]},
            {top["id"], bottom["id"], shoes["id"]},
        )

        # Right weather, wrong occasion: the parsed occasion is really applied.
        self.assertEqual(ask("CASUAL", "COLD", None)["outfits"], [])

    def test_a_place_without_a_time_still_checks_the_forecast(self):
        self.upload(category="TOP", item_type="TEE", color="white")
        self.upload(category="BOTTOM", item_type="JEANS", color="black")
        self.upload(category="SHOES", item_type="SNEAKERS", color="white")
        seen = {}

        def fake_forecast(when, location=None, lat=None, lon=None):
            seen["when"] = when
            seen["location"] = location
            return {"band": "MILD", "location": "Paris", "note": None}

        with patch("outfits.views.parse_outfit_request", return_value={
            "occasion": "CASUAL", "datetime": None, "location": "Paris",
        }), patch("outfits.views.resolve_forecast", side_effect=fake_forecast):
            res = self.client.post(
                "/api/outfits/suggest_from_text/",
                {"message": "walking around Paris"},
                format="json",
            )

        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(seen["location"], "Paris")
        self.assertIsInstance(seen["when"], datetime)
        body = res.json()
        self.assertEqual(body["occasion"], "CASUAL")
        self.assertEqual(body["weather_band"], "MILD")
        self.assertEqual(body["location"], "Paris")
        self.assertEqual(len(body["outfits"]), 1)

    def test_plain_text_request_rejects_bad_messages_and_a_down_model(self):
        self.assertEqual(
            self.client.post("/api/outfits/suggest_from_text/", {}, format="json").status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/outfits/suggest_from_text/", {"message": "   "}, format="json",
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/outfits/suggest_from_text/", {"message": "x" * 501}, format="json",
            ).status_code,
            400,
        )
        with patch("outfits.views.parse_outfit_request", side_effect=LLMError("down")):
            res = self.client.post(
                "/api/outfits/suggest_from_text/",
                {"message": "dinner tomorrow at 7"},
                format="json",
            )
        self.assertEqual(res.status_code, 503)
        self.assertIn("Couldn't read your request", res.json()["detail"])

    def test_plain_text_request_fails_soft_when_the_model_is_not_configured(self):
        # No key: parse_outfit_request raises before any HTTP call.
        with self.settings(LLM_API_KEY="", LLM_BASE_URL=""):
            res = self.client.post(
                "/api/outfits/suggest_from_text/",
                {"message": "brunch on Sunday"},
                format="json",
            )
        self.assertEqual(res.status_code, 503)
        self.assertIn("Couldn't read your request", res.json()["detail"])


class ClosetMaintenanceFlowTest(TempMediaMixin, TestCase):
    """Soft-delete undo, tag edits, add-from-link, and the demo closet."""

    def setUp(self):
        super().setUp()
        tagger = patch("closet.views.tag_clothing_item")
        self.tag_item = tagger.start()
        self.addCleanup(tagger.stop)
        self.addCleanup(_guard_clip().stop)
        self.user, self.client = user_client("casey")
        self.other, self.other_client = user_client("jamie")

    def upload(self, *, category, item_type, color):
        res = self.client.post("/api/closet/items/", {
            "image": tiny_image(f"{category}-{color}.png"),
            "category": category,
            "item_type": item_type,
            "color": color,
        }, format="multipart")
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()

    def test_soft_delete_undo_tag_edits_link_import_and_demo_closet(self):
        top = self.upload(category="TOP", item_type="TEE", color="white")
        bottom = self.upload(category="BOTTOM", item_type="JEANS", color="black")
        shoes = self.upload(category="SHOES", item_type="SNEAKERS", color="white")
        socks = self.upload(category="SOCKS", item_type="SOCKS", color="white")

        # --- soft delete, then undo ---
        self.assertEqual(self.client.delete(f"/api/closet/items/{shoes['id']}/").status_code, 204)
        visible = {row["id"] for row in self.client.get("/api/closet/items/").json()}
        self.assertNotIn(shoes["id"], visible)
        hidden = ClothingItem.all_objects.get(pk=shoes["id"])
        self.assertTrue(hidden.is_deleted)
        self.assertTrue(hidden.image.storage.exists(hidden.image.name))

        blocked = self.client.post("/api/outfits/", {
            "items": [top["id"], bottom["id"], shoes["id"]],
            "rating": "UP",
        }, format="json")
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(Outfit.objects.count(), 0)

        self.assertEqual(
            self.other_client.post(f"/api/closet/items/{shoes['id']}/restore/").status_code,
            404,
        )
        restored = self.client.post(f"/api/closet/items/{shoes['id']}/restore/")
        self.assertEqual(restored.status_code, 200, restored.content)
        self.assertIn(
            shoes["id"],
            {row["id"] for row in self.client.get("/api/closet/items/").json()},
        )
        saved = self.client.post("/api/outfits/", {
            "items": [top["id"], bottom["id"], shoes["id"]],
            "socks": socks["id"],
            "rating": "UP",
            "name": "Back on",
        }, format="json")
        self.assertEqual(saved.status_code, 201, saved.content)
        self.assertEqual(saved.json()["socks"], socks["id"])

        # The undo window is one minute. After that, restore purges the photo.
        self.assertEqual(self.client.delete(f"/api/closet/items/{socks['id']}/").status_code, 204)
        expired = ClothingItem.all_objects.get(pk=socks["id"])
        file_name = expired.image.name
        self.assertTrue(default_storage.exists(file_name))
        expired.deleted_at = timezone.now() - timedelta(minutes=2)
        expired.save(update_fields=["deleted_at"])
        too_late = self.client.post(f"/api/closet/items/{socks['id']}/restore/")
        self.assertEqual(too_late.status_code, 400)
        self.assertFalse(ClothingItem.all_objects.filter(pk=socks["id"]).exists())
        self.assertFalse(default_storage.exists(file_name))

        # --- tag edits stay with the person who made them ---
        edited = self.client.patch(f"/api/closet/items/{top['id']}/", {
            "color": "Navy",
            "item_type": "POLO",
        }, format="json")
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertEqual(edited.json()["color"], "navy")
        self.assertEqual(edited.json()["item_type"], "POLO")
        edits = rows(self.client.get("/api/closet/tag_edits/"))
        by_field = {edit["field"]: edit for edit in edits}
        self.assertEqual(by_field["COLOR"]["old_value"], "white")
        self.assertEqual(by_field["COLOR"]["new_value"], "navy")
        self.assertEqual(by_field["TYPE"]["old_value"], "TEE")
        self.assertEqual(by_field["TYPE"]["new_value"], "POLO")
        self.assertEqual(TagEdit.objects.filter(owner=self.user).count(), 2)
        self.assertEqual(rows(self.other_client.get("/api/closet/tag_edits/")), [])
        self.assertEqual(
            self.other_client.get(f"/api/closet/tag_edits/{edits[0]['id']}/").status_code,
            404,
        )
        self.assertEqual(
            self.other_client.patch(
                f"/api/closet/items/{top['id']}/", {"color": "red"}, format="json",
            ).status_code,
            404,
        )
        self.assertEqual(ClothingItem.objects.get(pk=top["id"]).color, "navy")

        # --- add from a link, then save it through the normal upload ---
        cutout = Image.new("RGBA", (8, 8), (20, 40, 200, 255))
        download = MagicMock()
        download.content = b"img"
        link = {
            "name": "Blue Oxford",
            "image_url": "http://cdn.example.test/oxford.jpg",
            "color": "blue",
            "brand": "Acme",
        }
        with patch("closet.views.read_product_link", return_value=link), \
             patch("closet.views.requests.get", return_value=download), \
             patch("closet.views.remove_background", return_value=cutout), \
             patch("closet.views.classify_attributes", return_value={
                 "category": "TOP", "item_type": "BUTTON_DOWN", "color": "blue", "brand": None,
             }):
            parsed = self.client.post(
                "/api/closet/items/from_link/",
                {"url": "http://shop.example.test/oxford"},
                format="json",
            )
        self.assertEqual(parsed.status_code, 200, parsed.content)
        self.assertTrue(parsed.json()["success"])
        prefill = parsed.json()["prefill"]
        self.assertEqual(prefill["brand"], "Acme")
        self.assertEqual(prefill["category"], "TOP")
        raw = base64.b64decode(prefill["image_base64"].split(",", 1)[1])
        before = ClothingItem.objects.count()
        uploaded = self.client.post("/api/closet/items/", {
            "image": SimpleUploadedFile("from-link.png", raw, content_type="image/png"),
            "category": prefill["category"],
            "color": prefill["color"],
            "brand": prefill["brand"],
            "item_type": "BUTTON_DOWN",
        }, format="multipart")
        self.assertEqual(uploaded.status_code, 201, uploaded.content)
        self.assertEqual(uploaded.json()["brand"], "Acme")
        self.assertEqual(uploaded.json()["color"], "blue")
        self.assertEqual(ClothingItem.objects.count(), before + 1)
        # Jamie does not see Casey's new shirt.
        self.assertNotIn(
            uploaded.json()["id"],
            {row["id"] for row in self.other_client.get("/api/closet/items/").json()},
        )

        # --- demo closet loads once, and clear only removes that user's copies ---
        self.tag_item.reset_mock()
        manifest = json.loads((settings.BASE_DIR / "demo_closet" / "manifest.json").read_text())
        loaded = self.client.post("/api/closet/items/demo/load/")
        self.assertEqual(loaded.status_code, 200, loaded.content)
        self.assertEqual(
            loaded.json()["message"],
            f"Successfully loaded {len(manifest)} demo items.",
        )
        demo = ClothingItem.objects.filter(owner=self.user, is_demo=True)
        self.assertEqual(demo.count(), len(manifest))
        self.tag_item.assert_not_called()
        tee = demo.get(notes="demo:white tee.jpg")
        self.assertEqual(tee.category, "TOP")
        self.assertEqual(tee.item_type, "TEE")
        self.assertEqual(tee.color, "white")
        self.assertTrue(tee.image.storage.exists(tee.image.name))
        again = self.client.post("/api/closet/items/demo/load/")
        self.assertEqual(again.json()["message"], "Successfully loaded 0 demo items.")
        self.assertEqual(demo.count(), len(manifest))

        jamie_demo = ClothingItem.objects.create(
            owner=self.other, category="TOP", color="red", image="jamie.jpg",
            is_demo=True, notes="demo:jamie.jpg",
        )
        cleared = self.client.delete("/api/closet/items/demo/clear/")
        self.assertEqual(cleared.status_code, 200, cleared.content)
        self.assertEqual(
            cleared.json()["message"],
            f"Successfully removed {len(manifest)} demo items.",
        )
        self.assertFalse(ClothingItem.all_objects.filter(owner=self.user, is_demo=True).exists())
        self.assertTrue(ClothingItem.objects.filter(pk=top["id"]).exists())
        self.assertTrue(ClothingItem.objects.filter(pk=bottom["id"]).exists())
        self.assertTrue(ClothingItem.objects.filter(pk=shoes["id"]).exists())
        self.assertTrue(ClothingItem.objects.filter(pk=uploaded.json()["id"]).exists())
        self.assertTrue(ClothingItem.all_objects.filter(pk=jamie_demo.pk).exists())
        # Jamie still has the demo row. None of Casey's clothes are in that list.
        jamie_ids = {row["id"] for row in self.other_client.get("/api/closet/items/").json()}
        self.assertEqual(jamie_ids, {jamie_demo.pk})
        casey_ids = {row["id"] for row in self.client.get("/api/closet/items/").json()}
        self.assertIn(top["id"], casey_ids)
        self.assertNotIn(jamie_demo.pk, casey_ids)
        self.assertNotIn(socks["id"], casey_ids)

    def test_demo_load_sets_occasion_weather_and_formality(self):
        """Demo load copies manifest occasions/weather and item_type.

        Formality is not its own column; the API derives it from item_type.
        Socks stay untagged so they still fit any occasion or weather.
        Upload tagging is not involved.
        """
        manifest = json.loads((settings.BASE_DIR / "demo_closet" / "manifest.json").read_text())
        loaded = self.client.post("/api/closet/items/demo/load/")
        self.assertEqual(loaded.status_code, 200, loaded.content)
        self.tag_item.assert_not_called()

        by_notes = {row["notes"]: row for row in self.client.get("/api/closet/items/").json()}
        self.assertEqual(len(by_notes), len(manifest))
        valid_occasions = {choice for choice, _label in ClothingItem.Occasion.choices}
        valid_weather = {choice for choice, _label in ClothingItem.WeatherBand.choices}
        for entry in manifest:
            row = by_notes[f"demo:{entry['filename']}"]
            self.assertEqual(row["item_type"], entry["item_type"])
            self.assertEqual(row["formality"], entry["formality"])
            self.assertEqual(row["occasions"], entry["occasions"])
            self.assertEqual(row["weather_bands"], entry["weather_bands"])
            self.assertTrue(set(row["occasions"]) <= valid_occasions)
            self.assertTrue(set(row["weather_bands"]) <= valid_weather)
            if entry["category"] == "SOCKS":
                self.assertEqual(row["occasions"], [])
                self.assertEqual(row["weather_bands"], [])
            else:
                self.assertTrue(row["occasions"])
                self.assertTrue(row["weather_bands"])

    @unittest.expectedFailure
    def test_clearing_the_demo_closet_removes_the_copied_photos(self):
        """Bug: DELETE /api/closet/items/demo/clear/ uses QuerySet.delete().

        That SQL delete does not call ClothingItem.delete(), so the photos
        copied into media stay on disk after the rows are gone. Instance
        delete (the undo-window purge) does remove the file.
        """
        loaded = self.client.post("/api/closet/items/demo/load/")
        self.assertEqual(loaded.status_code, 200, loaded.content)
        names = list(
            ClothingItem.objects.filter(owner=self.user, is_demo=True).values_list("image", flat=True)
        )
        self.assertTrue(names)
        self.assertTrue(all(default_storage.exists(name) for name in names))
        self.assertEqual(self.client.delete("/api/closet/items/demo/clear/").status_code, 200)
        self.assertFalse(ClothingItem.all_objects.filter(owner=self.user, is_demo=True).exists())
        leftovers = [name for name in names if default_storage.exists(name)]
        self.assertEqual(leftovers, [])
