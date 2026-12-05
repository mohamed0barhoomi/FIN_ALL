from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import ClientProfile, Role, normalize_phone

User = get_user_model()
PASSWORD = "MotDePasse!2026"


class DatabaseTests(TestCase):
    def test_runs_on_mariadb(self):
        self.assertEqual(connection.vendor, "mysql")
        self.assertTrue(connection.mysql_is_mariadb)


class UserModelTests(TestCase):
    def test_default_role_is_client(self):
        user = User.objects.create_user(username="baya", password=PASSWORD)
        self.assertEqual(user.role, Role.CLIENT)

    def test_superuser_role_is_admin(self):
        user = User.objects.create_superuser(username="root", email="root@example.tn", password=PASSWORD)
        self.assertEqual(user.role, Role.ADMIN)

    def test_several_users_without_phone(self):
        User.objects.create_user(username="a", password=PASSWORD, phone="")
        User.objects.create_user(username="b", password=PASSWORD)
        self.assertEqual(User.objects.filter(phone__isnull=True).count(), 2)

    def test_phone_is_unique(self):
        User.objects.create_user(username="a", password=PASSWORD, phone="+21620000000")
        with transaction.atomic(), self.assertRaises(IntegrityError):
            User.objects.create_user(username="b", password=PASSWORD, phone="+21620000000")


class AdminLoginTests(TestCase):
    """Django Admin garde sa connexion par session, basee sur le modele User."""

    def test_superuser_can_log_in_to_admin(self):
        User.objects.create_superuser(username="root", email="root@example.tn", password=PASSWORD)
        self.assertTrue(self.client.login(username="root", password=PASSWORD))
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/admin/accounts/clientprofile/").status_code, 200)

    def test_admin_requires_login(self):
        self.assertEqual(self.client.get("/admin/").status_code, 302)


class DocsTests(TestCase):
    def test_schema_and_swagger_are_served(self):
        self.assertEqual(self.client.get(reverse("schema")).status_code, 200)
        self.assertEqual(self.client.get(reverse("swagger-ui")).status_code, 200)

    def test_no_token_routes_and_no_auth_in_schema(self):
        self.assertEqual(self.client.post("/api/auth/token/").status_code, 404)
        schema = self.client.get(reverse("schema")).content.decode()
        self.assertNotIn("/api/auth/token", schema)
        self.assertNotIn("jwtAuth", schema)
        self.assertIn("/api/clients/", schema)


VALID_PROFILE = {
    "phone": "+21620123456",
    "full_name": "Baya Ben Salah",
    "region": "Kairouan",
    "activity": "Couture à domicile",
    "monthly_income": "650.000",
    "income_frequency": "irregular",
    "consent_given": True,
}


class ClientProfileModelTests(TestCase):
    def test_phone_is_normalized(self):
        for raw in ("20 123 456", "20-123-456", "0021620123456", "+216 20 123 456"):
            self.assertEqual(normalize_phone(raw), "+21620123456", raw)

    def test_phone_is_unique(self):
        ClientProfile.objects.create(phone="20123456", full_name="A", region="Tunis", activity="x", income_frequency="monthly")
        with transaction.atomic(), self.assertRaises(IntegrityError):
            ClientProfile.objects.create(phone="+21620123456", full_name="B", region="Tunis", activity="y", income_frequency="monthly")


class ClientProfileApiTests(TestCase):
    def setUp(self):
        # Aucun identifiant : l'API est publique.
        self.client = APIClient()

    def create(self, **changes):
        return self.client.post(reverse("client-create"), {**VALID_PROFILE, **changes}, format="json")

    def test_create_profile(self):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["phone"], "+21620123456")
        self.assertEqual(response.data["income_frequency"], "irregular")
        self.assertIn("created_at", response.data)
        self.assertEqual(ClientProfile.objects.count(), 1)

    def test_monthly_income_is_optional(self):
        payload = {k: v for k, v in VALID_PROFILE.items() if k != "monthly_income"}
        response = self.client.post(reverse("client-create"), payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["monthly_income"])

    def test_duplicate_phone_is_rejected_even_if_formatted_differently(self):
        self.create()
        response = self.create(phone="20 123 456")
        self.assertEqual(response.status_code, 400)
        self.assertIn("phone", response.data)
        self.assertEqual(ClientProfile.objects.count(), 1)

    def test_invalid_values_are_rejected(self):
        self.assertEqual(self.create(phone="123").status_code, 400)
        self.assertEqual(self.create(income_frequency="daily").status_code, 400)
        self.assertEqual(self.create(monthly_income="-5").status_code, 400)
        self.assertEqual(self.create(full_name="").status_code, 400)

    def test_retrieve_by_phone(self):
        self.create()
        for phone in ("+21620123456", "20123456"):
            response = self.client.get(reverse("client-by-phone", args=[phone]))
            self.assertEqual(response.status_code, 200, phone)
            self.assertEqual(response.data["full_name"], "Baya Ben Salah")

    def test_unknown_phone_returns_404(self):
        response = self.client.get(reverse("client-by-phone", args=["+21699999999"]))
        self.assertEqual(response.status_code, 404)
