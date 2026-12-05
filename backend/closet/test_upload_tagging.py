"""Upload and auto-tagging tests.

rembg and CLIP are never loaded. ``offline_tagger`` replaces background
removal and zero-shot classification with plain Python stand-ins, and a
guard on ``_load_clip`` fails the test if a code path reaches the real model.
"""

import base64
import io
import sys
import unittest
from types import ModuleType
from unittest.mock import MagicMock, patch

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from closet.models import ClothingItem, TagEdit
from closet.tagging import (
    _COLOR_LABELS,
    _ITEM_TYPE_PROMPTS,
    _OCCASION_PROMPTS_BY_CATEGORY,
    _PATTERN_PROMPTS,
    _WEATHER_PROMPTS,
    classify_attributes,
    remove_background,
    tag_clothing_item,
)
from closet.testing import TempMediaMixin, offline_tagger, tiny_image, user_client


class RemoveBackgroundTest(TestCase):
    def test_remove_background_uses_the_small_rembg_session(self):
        cutout = Image.new("RGBA", (6, 6), (1, 2, 3, 0))
        fake_rembg = ModuleType("rembg")
        fake_rembg.new_session = MagicMock(return_value="session")
        fake_rembg.remove = MagicMock(return_value=cutout)
        buffer = io.BytesIO()
        Image.new("RGB", (6, 6), (255, 0, 0)).save(buffer, format="PNG")

        with patch.dict(sys.modules, {"rembg": fake_rembg}):
            result = remove_background(buffer.getvalue())

        fake_rembg.new_session.assert_called_once_with("u2netp")
        self.assertIs(result, cutout)
        opened = fake_rembg.remove.call_args.args[0]
        self.assertEqual(opened.mode, "RGBA")
        self.assertEqual(fake_rembg.remove.call_args.kwargs["session"], "session")

    def test_missing_rembg_is_a_clear_error(self):
        # ``sys.modules["rembg"] = None`` makes ``import rembg`` raise ImportError
        # even when the package happens to be installed.
        with patch.dict(sys.modules, {"rembg": None}):
            with self.assertRaises(ValueError) as caught:
                remove_background(b"not-read-yet")
        self.assertIn("rembg", str(caught.exception))


class ClassifyAttributesOfflineTest(TestCase):
    def test_zero_shot_indexes_map_onto_the_tag_contract(self):
        """The four single-label calls are category, type, color, then pattern."""
        image = Image.new("RGB", (4, 4), (0, 0, 0))
        with patch("closet.tagging._load_clip", side_effect=AssertionError("CLIP must stay offline")), \
             patch("closet.tagging._zero_shot", side_effect=[0, 0, 0, 1]) as zero_shot, \
             patch("closet.tagging._multi_label_zero_shot", side_effect=[["CASUAL", "ATHLETIC"], ["MILD"]]) as multi:
            attrs = classify_attributes(image)

        self.assertEqual(zero_shot.call_count, 4)
        self.assertEqual(attrs, {
            "category": "TOP",  # first category prompt
            "item_type": next(iter(_ITEM_TYPE_PROMPTS)),  # TEE
            "color": _COLOR_LABELS[0],  # black
            "pattern": list(_PATTERN_PROMPTS)[1],  # striped
            "brand": None,
            "occasions": ["CASUAL", "ATHLETIC"],
            "weather_bands": ["MILD"],
        })
        # Occasion phrases depend on the category that was just chosen.
        self.assertIs(multi.call_args_list[0].args[1], _OCCASION_PROMPTS_BY_CATEGORY["TOP"])
        self.assertIs(multi.call_args_list[1].args[1], _WEATHER_PROMPTS)


class TagClothingItemTest(TempMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user, _client = user_client("tagger")

    def test_blank_fields_are_filled_and_a_cutout_is_saved(self):
        item = ClothingItem.objects.create(
            owner=self.user, category="TOP", image=tiny_image("tee.png"),
        )
        with offline_tagger() as (remove, classify):
            tag_clothing_item(item)

        remove.assert_called_once()
        classify.assert_called_once()
        item.refresh_from_db()
        self.assertEqual(item.category, "TOP")  # caller already set it
        self.assertEqual(item.item_type, "TEE")
        self.assertEqual(item.color, "blue")
        self.assertEqual(item.pattern, "striped")
        self.assertEqual(item.occasions, ["CASUAL"])
        self.assertEqual(item.weather_bands, ["MILD"])
        self.assertTrue(item.processed_image)
        self.assertTrue(item.processed_image.name.endswith("_nobg.png"))
        self.assertTrue(default_storage.exists(item.processed_image.name))

    def test_user_values_win_over_the_model(self):
        item = ClothingItem.objects.create(
            owner=self.user,
            category="SHOES",
            item_type="SNEAKERS",
            color="white",
            pattern="solid",
            brand="Nike",
            occasions=["ATHLETIC"],
            weather_bands=["HOT"],
            image=tiny_image("shoes.png"),
        )
        with offline_tagger():
            tag_clothing_item(item)

        item.refresh_from_db()
        self.assertEqual(item.category, "SHOES")
        self.assertEqual(item.item_type, "SNEAKERS")
        self.assertEqual(item.color, "white")
        self.assertEqual(item.pattern, "solid")
        self.assertEqual(item.brand, "Nike")
        self.assertEqual(item.occasions, ["ATHLETIC"])
        self.assertEqual(item.weather_bands, ["HOT"])

    def test_a_learned_correction_overrides_the_same_guess(self):
        previous = ClothingItem.objects.create(
            owner=self.user, category="TOP", color="blue", image=tiny_image("old.png"),
        )
        TagEdit.objects.create(
            owner=self.user, item=previous, field="COLOR", old_value="blue", new_value="navy",
        )
        item = ClothingItem.objects.create(
            owner=self.user, category="TOP", image=tiny_image("new.png"),
        )
        with offline_tagger():  # classifier says color=blue
            tag_clothing_item(item)

        item.refresh_from_db()
        self.assertEqual(item.color, "navy")

    def test_someone_elses_corrections_are_not_applied(self):
        other, _other_client = user_client("other-tagger")
        previous = ClothingItem.objects.create(
            owner=other, category="TOP", color="blue", image=tiny_image("theirs.png"),
        )
        TagEdit.objects.create(
            owner=other, item=previous, field="COLOR", old_value="blue", new_value="navy",
        )
        item = ClothingItem.objects.create(
            owner=self.user, category="TOP", image=tiny_image("mine.png"),
        )
        with offline_tagger():
            tag_clothing_item(item)

        item.refresh_from_db()
        self.assertEqual(item.color, "blue")

    def test_an_explicit_color_beats_a_learned_correction(self):
        previous = ClothingItem.objects.create(
            owner=self.user, category="TOP", color="blue", image=tiny_image("old.png"),
        )
        TagEdit.objects.create(
            owner=self.user, item=previous, field="COLOR", old_value="blue", new_value="navy",
        )
        item = ClothingItem.objects.create(
            owner=self.user, category="TOP", color="blue", image=tiny_image("stated.png"),
        )
        with offline_tagger():
            tag_clothing_item(item)

        item.refresh_from_db()
        self.assertEqual(item.color, "blue")

    def test_tagging_without_an_image_raises(self):
        item = ClothingItem.objects.create(
            owner=self.user, category="TOP", image=tiny_image("gone.png"),
        )
        item.image.delete(save=True)
        with offline_tagger() as (remove, _classify):
            with self.assertRaises(ValueError) as caught:
                tag_clothing_item(item)
        self.assertIn("no image", str(caught.exception))
        remove.assert_not_called()

    def test_a_model_failure_is_logged_and_reraised(self):
        item = ClothingItem.objects.create(
            owner=self.user, category="TOP", color="red", image=tiny_image("boom.png"),
        )
        with offline_tagger(background_error=RuntimeError("rembg down")):
            with self.assertRaises(RuntimeError):
                tag_clothing_item(item)
        item.refresh_from_db()
        self.assertEqual(item.color, "red")
        self.assertFalse(item.processed_image)


class UploadAutoTagTest(TempMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user, self.client = user_client("uploader")

    def _upload(self, **fields):
        payload = {"image": fields.pop("image", tiny_image())}
        payload.update(fields)
        return self.client.post("/api/closet/items/", payload, format="multipart")

    def test_upload_saves_model_tags_and_the_cutout(self):
        with offline_tagger() as (remove, classify):
            res = self._upload()  # no category: the model has to supply one

        self.assertEqual(res.status_code, 201, res.content)
        remove.assert_called_once()
        classify.assert_called_once()
        body = res.json()
        self.assertEqual(body["owner"], self.user.id)
        self.assertEqual(body["category"], "TOP")
        self.assertEqual(body["item_type"], "TEE")
        self.assertEqual(body["color"], "blue")
        self.assertEqual(body["pattern"], "striped")
        self.assertEqual(body["occasions"], ["CASUAL"])
        self.assertEqual(body["weather_bands"], ["MILD"])
        self.assertTrue(body["processed_image_url"])
        item = ClothingItem.objects.get(pk=body["id"])
        self.assertEqual(item.owner_id, self.user.id)
        self.assertTrue(default_storage.exists(item.processed_image.name))

    def test_fields_the_user_sent_are_not_overwritten(self):
        with offline_tagger():
            res = self._upload(
                category="SHOES",
                item_type="SNEAKERS",
                color="White",
                pattern="solid",
                brand="Nike",
            )

        self.assertEqual(res.status_code, 201, res.content)
        body = res.json()
        self.assertEqual(body["category"], "SHOES")
        self.assertEqual(body["item_type"], "SNEAKERS")
        self.assertEqual(body["color"], "white")
        self.assertEqual(body["pattern"], "solid")
        self.assertEqual(body["brand"], "Nike")
        # Occasions were left blank, so the model still fills those.
        self.assertEqual(body["occasions"], ["CASUAL"])
        self.assertEqual(body["weather_bands"], ["MILD"])

    def test_a_spoofed_owner_is_ignored(self):
        other, _other = user_client("not-the-uploader")
        with offline_tagger():
            res = self._upload(category="TOP", owner=other.id)

        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["owner"], self.user.id)
        self.assertFalse(ClothingItem.objects.filter(owner=other).exists())

    def test_another_user_cannot_fetch_or_retag_the_upload(self):
        with offline_tagger():
            item_id = self._upload(category="TOP", color="red").json()["id"]
        _other, other_client = user_client("stranger")

        self.assertEqual(other_client.get(f"/api/closet/items/{item_id}/").status_code, 404)
        with offline_tagger() as (remove, _classify):
            res = other_client.post(f"/api/closet/items/{item_id}/retag/")
        self.assertEqual(res.status_code, 404)
        remove.assert_not_called()
        self.assertEqual(ClothingItem.objects.get(pk=item_id).color, "red")

    def test_retag_fills_a_blank_field_and_leaves_the_users_color(self):
        with offline_tagger():
            created = self._upload(category="TOP", color="red")
        item_id = created.json()["id"]
        self.assertEqual(created.json()["item_type"], "TEE")
        self.assertEqual(created.json()["color"], "red")

        cleared = self.client.patch(
            f"/api/closet/items/{item_id}/", {"item_type": ""}, format="json",
        )
        self.assertEqual(cleared.status_code, 200)

        guess = {
            "category": "BOTTOM",
            "item_type": "HOODIE",
            "color": "green",
            "pattern": "floral",
            "brand": "Guessed",
            "occasions": ["FORMAL"],
            "weather_bands": ["COLD"],
        }
        with offline_tagger(guess) as (remove, _classify):
            res = self.client.post(f"/api/closet/items/{item_id}/retag/")

        self.assertEqual(res.status_code, 200, res.content)
        remove.assert_called_once()
        body = res.json()
        self.assertEqual(body["category"], "TOP")  # user picked this
        self.assertEqual(body["color"], "red")  # user picked this
        self.assertEqual(body["item_type"], "HOODIE")  # was cleared, so the new guess lands
        self.assertEqual(body["pattern"], "striped")  # already filled, so retag leaves it
        self.assertEqual(body["brand"], "Guessed")  # was blank

    def test_past_color_corrections_apply_on_the_next_upload_for_that_user_only(self):
        with offline_tagger():
            first = self._upload()
        self.assertEqual(first.json()["color"], "blue")
        patched = self.client.patch(
            f"/api/closet/items/{first.json()['id']}/", {"color": "navy"}, format="json",
        )
        self.assertEqual(patched.status_code, 200)
        edit = TagEdit.objects.get(owner=self.user, field="COLOR")
        self.assertEqual(edit.old_value, "blue")
        self.assertEqual(edit.new_value, "navy")

        with offline_tagger():
            second = self._upload()
        self.assertEqual(second.json()["color"], "navy")

        _other, other_client = user_client("no-history")
        with offline_tagger():
            theirs = other_client.post(
                "/api/closet/items/", {"image": tiny_image("theirs.png")}, format="multipart",
            )
        self.assertEqual(theirs.status_code, 201, theirs.content)
        self.assertEqual(theirs.json()["color"], "blue")

    def test_upload_without_a_category_is_rejected_when_tagging_fails(self):
        with offline_tagger(background_error=RuntimeError("rembg down")):
            res = self._upload()

        self.assertEqual(res.status_code, 400)
        self.assertIn("category", res.json())
        self.assertIn("auto-detect", str(res.json()["category"]))
        self.assertEqual(ClothingItem.all_objects.count(), 0)

    def test_a_tagger_crash_does_not_drop_an_item_the_user_already_categorized(self):
        """The view re-raises when a category was provided.

        The row has to survive that error: the user did pick a category, and
        deleting it would throw away a photo they just uploaded.
        """
        self.client.raise_request_exception = False
        with offline_tagger(background_error=RuntimeError("rembg down")):
            res = self._upload(category="TOP", color="red")

        self.assertGreaterEqual(res.status_code, 500)
        saved = ClothingItem.objects.get()
        self.assertEqual(saved.category, "TOP")
        self.assertEqual(saved.color, "red")
        self.assertEqual(saved.owner_id, self.user.id)

    def test_a_gif_is_rejected_and_the_tagger_is_not_called(self):
        # A real GIF, not a PNG with a gif name: Django sniffs the bytes and
        # rewrites the content type before our check runs.
        gif = tiny_image("anim.gif", fmt="GIF", content_type="image/gif")
        with offline_tagger() as (remove, _classify):
            res = self._upload(image=gif, category="TOP")
        self.assertEqual(res.status_code, 400)
        self.assertIn("Unsupported", str(res.json()))
        remove.assert_not_called()
        self.assertEqual(ClothingItem.all_objects.count(), 0)

    def test_a_corrupt_file_is_rejected_before_tagging(self):
        junk = SimpleUploadedFile("junk.png", b"this is not an image", content_type="image/png")
        with offline_tagger() as (remove, _classify):
            res = self._upload(image=junk, category="TOP")
        self.assertEqual(res.status_code, 400)
        self.assertIn("image", res.json())
        remove.assert_not_called()
        self.assertEqual(ClothingItem.all_objects.count(), 0)

    def test_an_image_over_10mb_is_rejected_before_tagging(self):
        huge = tiny_image("huge.png")
        huge = SimpleUploadedFile(
            "huge.png",
            huge.read() + b"\x00" * (10 * 1024 * 1024),
            content_type="image/png",
        )
        with offline_tagger() as (remove, _classify):
            res = self._upload(image=huge, category="TOP")
        self.assertEqual(res.status_code, 400)
        self.assertIn("too large", str(res.json()).lower())
        remove.assert_not_called()
        self.assertEqual(ClothingItem.all_objects.count(), 0)

    def test_an_upload_without_an_image_is_rejected(self):
        with offline_tagger() as (remove, _classify):
            res = self.client.post("/api/closet/items/", {"category": "TOP"}, format="multipart")
        self.assertEqual(res.status_code, 400)
        self.assertIn("image", res.json())
        remove.assert_not_called()


class TagEditRecordingTest(TestCase):
    def test_a_real_change_is_recorded_and_recasing_is_not(self):
        user, client = user_client("editor")
        item = ClothingItem.objects.create(
            owner=user, category="TOP", color="white", image="test.jpg",
        )
        same = client.patch(f"/api/closet/items/{item.id}/", {"color": "WHITE"}, format="json")
        self.assertEqual(same.status_code, 200)
        self.assertEqual(same.json()["color"], "white")
        self.assertEqual(TagEdit.objects.count(), 0)

        changed = client.patch(
            f"/api/closet/items/{item.id}/",
            {"color": "navy", "pattern": "Plaid"},
            format="json",
        )
        self.assertEqual(changed.status_code, 200)
        edits = {edit.field: edit for edit in TagEdit.objects.filter(owner=user)}
        self.assertEqual(edits["COLOR"].old_value, "white")
        self.assertEqual(edits["COLOR"].new_value, "navy")
        self.assertEqual(edits["PATTERN"].old_value, "")
        self.assertEqual(edits["PATTERN"].new_value, "plaid")


class FromLinkTest(TestCase):
    def setUp(self):
        super().setUp()
        self.user, self.client = user_client("linker")
        guard = patch(
            "closet.tagging._load_clip",
            side_effect=AssertionError("CLIP must stay offline"),
        )
        guard.start()
        self.addCleanup(guard.stop)

    def _post(self, link, *, attrs=None, download_error=None, image_bytes=b"img"):
        def fake_get(url, timeout=10):
            if download_error is not None:
                raise download_error
            response = MagicMock()
            response.content = image_bytes
            return response

        cutout = Image.new("RGBA", (4, 4), (9, 9, 9, 255))
        with patch("closet.views.read_product_link", return_value=link) as reader, \
             patch("closet.views.requests.get", side_effect=fake_get) as download, \
             patch("closet.views.remove_background", return_value=cutout) as remove, \
             patch("closet.views.classify_attributes", return_value=attrs or {
                 "category": "TOP",
                 "item_type": "BUTTON_DOWN",
                 "color": "blue",
                 "brand": None,
             }) as classify:
            res = self.client.post(
                "/api/closet/items/from_link/",
                {"url": "http://shop.example.test/oxford"},
                format="json",
            )
        return res, reader, download, remove, classify

    def test_a_product_link_prefills_tags_and_does_not_save(self):
        before = ClothingItem.objects.count()
        res, reader, download, remove, classify = self._post({
            "name": "Blue Oxford",
            "image_url": "http://cdn.example.test/oxford.jpg",
            "color": "red",
            "brand": "Acme",
        })

        self.assertEqual(res.status_code, 200, res.content)
        self.assertTrue(res.json()["success"])
        self.assertEqual(ClothingItem.objects.count(), before)
        reader.assert_called_once_with("http://shop.example.test/oxford")
        download.assert_called_once()
        remove.assert_called_once()
        classify.assert_called_once()
        prefill = res.json()["prefill"]
        self.assertEqual(prefill["name"], "Blue Oxford")
        self.assertEqual(prefill["category"], "TOP")
        # CLIP's color wins over the page's color when both exist.
        self.assertEqual(prefill["color"], "blue")
        self.assertEqual(prefill["brand"], "Acme")
        self.assertTrue(prefill["image_base64"].startswith("data:image/png;base64,"))
        raw = base64.b64decode(prefill["image_base64"].split(",", 1)[1])
        self.assertTrue(raw.startswith(b"\x89PNG"))

    def test_page_color_is_kept_when_the_model_has_none(self):
        res, *_rest = self._post(
            {"name": "Shirt", "image_url": "http://cdn.example.test/s.jpg", "color": "navy", "brand": None},
            attrs={"category": "TOP", "item_type": "TEE", "color": None, "brand": None},
        )
        self.assertEqual(res.json()["prefill"]["color"], "navy")

    @unittest.expectedFailure
    def test_from_link_returns_the_guessed_item_type(self):
        """Bug: classify_attributes returns item_type, and the Upload page reads
        prefill.item_type, but the from_link response never includes it.
        """
        res, *_rest = self._post({
            "name": "Blue Oxford",
            "image_url": "http://cdn.example.test/oxford.jpg",
            "color": "blue",
            "brand": "Acme",
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["prefill"].get("item_type"), "BUTTON_DOWN")

    def test_a_missing_url_is_rejected_without_fetching(self):
        with patch("closet.views.read_product_link", side_effect=AssertionError("should not fetch")):
            res = self.client.post("/api/closet/items/from_link/", {}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("URL", res.json()["message"])
        self.assertEqual(ClothingItem.objects.count(), 0)

    def test_a_page_with_no_image_asks_the_user_to_fill_in_the_rest(self):
        with patch("closet.views.requests.get", side_effect=AssertionError("should not download")), \
             patch("closet.views.remove_background", side_effect=AssertionError("should not cut out")), \
             patch("closet.views.read_product_link", return_value={
                 "name": "Mystery tee", "image_url": None, "color": "green", "brand": "Gap",
             }):
            res = self.client.post(
                "/api/closet/items/from_link/",
                {"url": "http://shop.example.test/tee"},
                format="json",
            )

        self.assertEqual(res.status_code, 200, res.content)
        self.assertFalse(res.json()["success"])
        self.assertIn("fill in manually", res.json()["message"])
        prefill = res.json()["prefill"]
        self.assertEqual(prefill["name"], "Mystery tee")
        self.assertEqual(prefill["color"], "green")
        self.assertEqual(prefill["brand"], "Gap")
        self.assertIsNone(prefill["category"])
        self.assertIsNone(prefill["image_base64"])
        self.assertEqual(ClothingItem.objects.count(), 0)

    def test_a_download_failure_still_returns_the_page_text(self):
        res, _reader, _download, remove, classify = self._post(
            {"name": "Blue Oxford", "image_url": "http://cdn.example.test/oxford.jpg", "color": "blue", "brand": "Acme"},
            download_error=ConnectionError("timed out"),
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertFalse(res.json()["success"])
        self.assertIn("Couldn't process image", res.json()["message"])
        self.assertEqual(res.json()["prefill"]["name"], "Blue Oxford")
        self.assertEqual(res.json()["prefill"]["brand"], "Acme")
        self.assertIsNone(res.json()["prefill"]["image_base64"])
        remove.assert_not_called()
        classify.assert_not_called()
        self.assertEqual(ClothingItem.objects.count(), 0)


class AnonymousUploadTest(TestCase):
    def test_anonymous_upload_does_not_create_an_item(self):
        client = APIClient()
        with offline_tagger() as (remove, _classify):
            res = client.post(
                "/api/closet/items/",
                {"image": tiny_image(), "category": "TOP"},
                format="multipart",
            )
        self.assertEqual(res.status_code, 401)
        remove.assert_not_called()
        self.assertEqual(ClothingItem.all_objects.count(), 0)
