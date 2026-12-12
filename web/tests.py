import base64
import json
from pathlib import Path
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from .models import Client

DEMO = Path(__file__).resolve().parent.parent / "demo"

class ReviewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.member = User.objects.create_user(username="reviewer", password="test-only-password-123")
        self.other = User.objects.create_user(username="other", password="test-only-password-123")
        self.account = Client.objects.create(name="Fictional client", configuration=json.loads((DEMO/"config.json").read_text()))
        self.account.members.add(self.member)
    def payload(self, **overrides):
        data = dict(client=self.account.pk, close="2026-11-30", bank_start="2026-11-01", bank_end="2026-12-05",
                    stripe=SimpleUploadedFile("stripe.csv",(DEMO/"stripe.csv").read_bytes()),
                    bank=SimpleUploadedFile("bank.csv",(DEMO/"bank.csv").read_bytes()))
        data.update(overrides)
        return data
    def test_login_required(self):
        self.assertRedirects(self.client.get("/"), "/login/?next=/")
        self.assertEqual(self.client.post("/reconcile/", self.payload()).status_code, 302)
    def test_client_isolation(self):
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get("/"), self.account.name)
        self.assertEqual(self.client.post("/reconcile/", self.payload()).status_code,404)
    def test_review_and_both_downloads(self):
        self.client.force_login(self.member)
        response = self.client.post("/reconcile/",self.payload())
        self.assertEqual(response.status_code,200)
        self.assertContains(response,"Ambiguous")
        self.assertContains(response,"Late match")
        self.assertContains(response,"data:text/html;base64,")
        self.assertContains(response,"data:text/csv;base64,")
        self.assertIn("po_ambiguous",base64.b64decode(response.context["csv_data"]).decode())
        self.assertNotIn("po_normal",base64.b64decode(response.context["csv_data"]).decode())
        self.assertIn("po_normal",base64.b64decode(response.context["report_data"]).decode())
        self.assertEqual(response["Cache-Control"],"no-store")
    def test_invalid_client(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.post("/reconcile/",self.payload(client="invalid")).status_code,404)
    def test_invalid_close(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.post("/reconcile/",self.payload(close="2026-11-29")).status_code,400)
