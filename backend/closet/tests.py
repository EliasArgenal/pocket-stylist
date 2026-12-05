from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token

from .models import ClothingItem


class DeleteClothingItemTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user('owner', 'o@t.com', 'pass')
        self.other = User.objects.create_user('other', 'x@t.com', 'pass')

        self.image = SimpleUploadedFile(
            "test.jpg",
            b"\xff\xd8\xff\xe0" + b"\x00" * 100,
            content_type="image/jpeg",
        )
        self.item = ClothingItem.objects.create(
            owner=self.owner, category="TOP", color="white",
        )
        self.item.image.save("test.jpg", self.image, save=True)

        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.owner).key}"
        )

    def test_delete_soft_hides_the_item_and_keeps_its_photo(self):
        """DELETE hides the item. The photo stays so /restore/ can undo it.

        This used to expect the file to disappear immediately. That fights
        the undo window, so the assertion matches the shipped soft delete.
        Permanent file cleanup is covered once the window has passed.
        """
        file_name = self.item.image.name
        self.assertTrue(self.item.image.storage.exists(file_name))

        res = self.client.delete(f"/api/closet/items/{self.item.id}/")

        self.assertEqual(res.status_code, 204)
        self.assertFalse(ClothingItem.objects.filter(id=self.item.id).exists())
        hidden = ClothingItem.all_objects.get(id=self.item.id)
        self.assertTrue(hidden.is_deleted)
        self.assertIsNotNone(hidden.deleted_at)
        self.assertTrue(self.item.image.storage.exists(file_name))

    def test_other_user_cannot_delete(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.other).key}"
        )
        res = self.client.delete(f"/api/closet/items/{self.item.id}/")
        self.assertEqual(res.status_code, 404)
        self.assertTrue(ClothingItem.objects.filter(id=self.item.id).exists())

class OverrideTagTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user('override_owner', 'oo@t.com', 'pass')
        self.other = User.objects.create_user('override_other', 'xo@t.com', 'pass')
        self.item = ClothingItem.objects.create(
            owner=self.owner, category='TOP', color='white',
        )
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.owner).key}"
        )

    def test_user_can_override_color(self):
        res = self.client.patch(
            f'/api/closet/items/{self.item.id}/',
            {'color': 'black'},
            format='json',
        )
        self.assertEqual(res.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.color, 'black')

    def test_other_user_cannot_override(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.other).key}"
        )
        res = self.client.patch(
            f'/api/closet/items/{self.item.id}/',
            {'color': 'red'},
            format='json',
        )
        self.assertEqual(res.status_code, 404)
        self.item.refresh_from_db()
        self.assertEqual(self.item.color, 'white')