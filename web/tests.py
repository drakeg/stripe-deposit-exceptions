import base64
import json
from pathlib import Path
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from .models import Client, OwnerSetup

DEMO = Path(__file__).resolve().parent.parent / "demo"

class ReviewTests(TestCase):
    def setUp(self):
        OwnerSetup.objects.create(pk=1)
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

class ClientConfigurationTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_superuser(username="owner",password="test-only-owner-password-123")
        self.member = get_user_model().objects.create_user(username="member",password="test-only-member-password-123")
        self.data = dict(name="New client",members=[self.member.pk],firm_name="",accent_color="#245467",
                         bank_date="Posted",bank_amount="Credit",bank_description="Memo",bank_id="",
                         bank_date_format="%m/%d/%Y",stripe_date_format="%Y-%m-%d %H:%M:%S",
                         bank_credit_sign="-1",days_before=1,days_after=5,post_close_days=5)
    def test_owner_can_create_configuration(self):
        self.client.force_login(self.owner)
        url="/admin/web/client/add/"
        self.assertContains(self.client.get(url),"Bank export mapping")
        response=self.client.post(url,self.data)
        self.assertEqual(response.status_code,302, response.context and response.context.get("errors"))
        account=Client.objects.get(name="New client")
        self.assertEqual(account.configuration["bank_columns"],{"date":"Posted","amount":"Credit","description":"Memo"})
        self.assertEqual(account.configuration["bank_credit_sign"],-1)
        self.assertEqual(account.configuration["firm_name"],"New client")
        self.assertTrue(account.members.filter(pk=self.member.pk).exists())
    def test_duplicate_mapping_and_invalid_window(self):
        from .forms import ClientConfigurationForm
        form=ClientConfigurationForm(data={**self.data,"bank_amount":"Posted","days_after":32})
        self.assertFalse(form.is_valid())
        self.assertIn("days_after",form.errors)
        self.assertIn("Bank column names must be distinct.",form.non_field_errors())
    def test_edit_preserves_existing_extra_configuration(self):
        from .forms import ClientConfigurationForm
        account=Client.objects.create(name="Existing",configuration={"summary_totals":{"po_demo":"5.00"},"logo":"logo.png","bank_date_format":"%d-%m-%Y"})
        form=ClientConfigurationForm(instance=account,data={**self.data,"bank_date_format":"%d-%m-%Y"})
        self.assertTrue(form.is_valid(),form.errors)
        saved=form.save()
        self.assertEqual(saved.configuration["summary_totals"],{"po_demo":"5.00"})
        self.assertEqual(saved.configuration["logo"],"logo.png")
    def test_staff_without_owner_permissions_cannot_manage_clients(self):
        self.member.is_staff=True
        self.member.save()
        self.client.force_login(self.member)
        self.assertEqual(self.client.get("/admin/web/client/add/").status_code,403)

class DeploymentHostTests(TestCase):
    def test_branch_alias_from_platform_metadata(self):
        import os
        import subprocess
        import sys
        alias = "stripe-deposit-exceptions-git-example-team.vercel.app"
        env = dict(os.environ, VERCEL="1", BUILD_STATIC="1",
                   VERCEL_BRANCH_URL=alias, VERCEL_URL="deployment.vercel.app",
                   DJANGO_ALLOWED_HOSTS="localhost")
        script = ("from web import settings; "
                  "assert " + repr(alias) + " in settings.ALLOWED_HOSTS; "
                  "assert 'https://" + alias + "' in settings.CSRF_TRUSTED_ORIGINS; "
                  "assert '*' not in settings.ALLOWED_HOSTS; "
                  "assert '.vercel.app' not in settings.ALLOWED_HOSTS")
        subprocess.run([sys.executable,"-c",script],env=env,check=True)

class FirstRunTests(TestCase):
    def payload(self, username="firstowner"):
        return {"username":username,"email":"owner@example.test","password1":"Strong-test-password-938!","password2":"Strong-test-password-938!"}
    def test_empty_installation_redirects_to_setup(self):
        self.assertRedirects(self.client.get("/login/"),"/setup/")
        self.assertContains(self.client.get("/setup/"),"Create administrator")
        self.assertRedirects(self.client.get("/admin/login/"),"/setup/")
    def test_setup_creates_owner_and_closes(self):
        response=self.client.post("/setup/",self.payload())
        self.assertRedirects(response,"/admin/")
        user=get_user_model().objects.get(username="firstowner")
        self.assertTrue(user.is_superuser and user.is_staff)
        self.assertTrue(user.check_password(self.payload()["password1"]))
        self.client.logout()
        self.assertRedirects(self.client.post("/setup/",self.payload("secondowner")),"/login/")
        self.assertEqual(get_user_model().objects.count(),1)
        user.delete()
        self.assertRedirects(self.client.get("/setup/"),"/login/")
    def test_existing_superuser_closes_setup(self):
        get_user_model().objects.create_superuser(username="existing",password="Strong-test-password-938!")
        self.assertRedirects(self.client.get("/setup/"),"/login/")
    def test_invalid_password_does_not_close_setup(self):
        data=self.payload()
        data.update(password1="123",password2="123")
        self.assertEqual(self.client.post("/setup/",data).status_code,200)
        self.assertFalse(OwnerSetup.objects.exists())
        self.assertFalse(get_user_model().objects.exists())
    def test_setup_requires_normal_csrf_protection(self):
        from django.test import Client as Browser
        self.assertEqual(Browser(enforce_csrf_checks=True).post("/setup/",self.payload()).status_code,403)

class SecureBrowserFormTests(TestCase):
    def test_https_setup_preserves_same_origin_referrer(self):
        from django.test import Client as Browser
        browser = Browser(enforce_csrf_checks=True)
        page = browser.get("/setup/", secure=True)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page["Referrer-Policy"], "same-origin")
        data = {"csrfmiddlewaretoken": browser.cookies["csrftoken"].value,
                "username": "owner", "email": "owner@example.test",
                "password1": "Strong-test-password-938!",
                "password2": "Strong-test-password-938!"}
        for origin in ("null", "https://untrusted.example"):
            self.assertEqual(browser.post("/setup/", data, secure=True,
                                          HTTP_ORIGIN=origin).status_code, 403)
        self.assertFalse(OwnerSetup.objects.exists())
        response = browser.post("/setup/", data, secure=True,
                                HTTP_ORIGIN="https://testserver")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(get_user_model().objects.get(username="owner").is_superuser)

    def test_https_setup_accepts_same_origin_referer_fallback(self):
        from django.test import Client as Browser
        browser = Browser(enforce_csrf_checks=True)
        browser.get("/setup/", secure=True)
        response = browser.post("/setup/", {
            "csrfmiddlewaretoken": browser.cookies["csrftoken"].value,
            "username": "owner", "email": "owner@example.test",
            "password1": "Strong-test-password-938!",
            "password2": "Strong-test-password-938!",
        }, secure=True, HTTP_REFERER="https://testserver/setup/")
        self.assertEqual(response.status_code, 302)

class AdminThemeTests(TestCase):
    def test_login_and_admin_use_shared_branding(self):
        OwnerSetup.objects.create(pk=1)
        login = self.client.get("/admin/login/")
        self.assertContains(login, "web/theme.css")
        self.assertContains(login, "web/admin.css")
        owner = get_user_model().objects.create_superuser(
            username="theme-owner", password="test-only-password-123")
        self.client.force_login(owner)
        for url in ("/admin/", "/admin/web/client/", "/admin/web/client/add/"):
            response = self.client.get(url)
            self.assertContains(response, "Deposit reconciliation")
            self.assertContains(response, "web/admin.css")
            self.assertContains(response, "Developed by Mad Mallard Solutions")
        self.assertContains(self.client.get("/"), "web/theme.css")

    def test_theme_assets_discoverable(self):
        from django.contrib.staticfiles import finders
        for path in ("web/theme.css", "web/admin.css"):
            self.assertIsNotNone(finders.find(path))
