from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import WearLog
from .tests import make_item, make_outfit


class WearLogTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("elias", "e@t.com", "pass")
        self.other = User.objects.create_user("other", "o@t.com", "pass")
        items = [make_item(self.user, "TOP", "white"), make_item(self.user, "BOTTOM", "black"),
                 make_item(self.user, "SHOES", "black")]
        self.outfit = make_outfit(self.user, items, rating="UP")
        self.outfit2 = make_outfit(self.user, items[:2], rating="UP")
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")

    def wear(self, outfit, day=None):
        body = {"date": day} if day else {}
        return self.client.post(f"/api/outfits/{outfit.pk}/wear/", body, format="json")

    def test_log_today_by_default(self):
        res = self.wear(self.outfit)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["date"], timezone.localdate().isoformat())
        self.assertTrue(res.json()["outfit_details"]["item_details"])

    def test_log_past_date(self):
        self.assertEqual(self.wear(self.outfit, "2026-11-10").status_code, 201)

    def test_future_date_rejected(self):
        future = (timezone.localdate() + timedelta(days=5)).isoformat()
        self.assertEqual(self.wear(self.outfit, future).status_code, 400)
        self.assertEqual(WearLog.objects.count(), 0)

    def test_bad_date_rejected(self):
        self.assertEqual(self.wear(self.outfit, "nope").status_code, 400)

    def test_same_outfit_on_several_days_and_several_outfits_one_day(self):
        self.wear(self.outfit, "2026-11-10")
        self.wear(self.outfit, "2026-11-11")
        self.wear(self.outfit2, "2026-11-10")
        self.assertEqual(WearLog.objects.count(), 3)

    def test_same_outfit_same_day_not_duplicated(self):
        self.assertEqual(self.wear(self.outfit, "2026-11-10").status_code, 201)
        self.assertEqual(self.wear(self.outfit, "2026-11-10").status_code, 200)
        self.assertEqual(WearLog.objects.count(), 1)

    def test_list_by_month(self):
        self.wear(self.outfit, "2026-10-30")
        self.wear(self.outfit, "2026-11-10")
        self.wear(self.outfit2, "2026-11-11")
        nov = self.client.get("/api/outfits/wear_log/?month=2026-11").json()
        self.assertEqual(sorted(e["date"] for e in nov), ["2026-11-10", "2026-11-11"])
        self.assertEqual(len(self.client.get("/api/outfits/wear_log/").json()), 3)
        self.assertEqual(self.client.get("/api/outfits/wear_log/?month=bad").status_code, 400)

    def test_delete_entry(self):
        entry_id = self.wear(self.outfit, "2026-11-10").json()["id"]
        self.assertEqual(self.client.delete(f"/api/outfits/wear_log/{entry_id}/").status_code, 204)
        self.assertEqual(WearLog.objects.count(), 0)

    def test_cannot_touch_someone_elses_outfit_or_log(self):
        theirs = make_outfit(self.other, [make_item(self.other, "TOP", "red")], rating="UP")
        self.assertEqual(self.wear(theirs).status_code, 404)
        entry = WearLog.objects.create(owner=self.other, outfit=theirs, date=date(2026, 11, 10))
        self.assertEqual(self.client.delete(f"/api/outfits/wear_log/{entry.pk}/").status_code, 404)
        self.assertEqual(self.client.get("/api/outfits/wear_log/").json(), [])
