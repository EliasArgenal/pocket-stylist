"""Shared fixtures for API tests.

This module is not named ``test*.py``, so Django's runner does not collect it.
"""

import copy
import io
import tempfile
from contextlib import contextmanager
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient


def tiny_image(name="piece.png", *, fmt="PNG", content_type="image/png", color=(180, 40, 40), size=(8, 8)):
    """A real image small enough for the upload validators (Pillow can open it)."""
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=content_type)


def user_client(username, password="pass"):
    """Create a user and an APIClient authenticated the way the React app is.

    There is no public register or login route. The frontend sends a DRF
    token (``VITE_API_TOKEN``); tests do the same.
    """
    user = get_user_model().objects.create_user(username, f"{username}@example.com", password)
    client = APIClient()
    token = Token.objects.create(user=user)
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return user, client


def rows(response):
    """Paginated DRF bodies use ``results``. The closet list is a bare array."""
    data = response.json()
    if isinstance(data, dict) and "results" in data:
        return data["results"]
    return data


# What the mocked CLIP tagger reports. Copied per call: the pipeline mutates
# the dict when it applies a user's past corrections.
DEFAULT_ATTRS = {
    "category": "TOP",
    "item_type": "TEE",
    "color": "blue",
    "pattern": "striped",
    "brand": None,
    "occasions": ["CASUAL"],
    "weather_bands": ["MILD"],
}


@contextmanager
def offline_tagger(attrs=None, *, background_error=None):
    """Run the tagging pipeline without rembg or CLIP.

    ``background_error`` is raised from the background-removal step, which is
    how upload tests simulate a model failure.
    """
    template = copy.deepcopy(DEFAULT_ATTRS if attrs is None else attrs)

    def fake_remove(image_file):
        if background_error is not None:
            raise background_error
        return Image.new("RGBA", (8, 8), (10, 20, 30, 255))

    def fake_classify(image):
        return copy.deepcopy(template)

    with patch("closet.tagging._load_clip", side_effect=AssertionError("CLIP must stay offline in tests")), \
         patch("closet.tagging.remove_background", side_effect=fake_remove) as remove, \
         patch("closet.tagging.classify_attributes", side_effect=fake_classify) as classify:
        yield remove, classify


class TempMediaMixin:
    """Point MEDIA_ROOT at a temp directory so uploads do not touch the repo."""

    def setUp(self):
        super().setUp()
        self._media = tempfile.TemporaryDirectory()
        self.addCleanup(self._media.cleanup)
        override = override_settings(MEDIA_ROOT=self._media.name)
        override.enable()
        self.addCleanup(override.disable)
