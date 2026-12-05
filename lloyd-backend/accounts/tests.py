from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Role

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


class JWTTests(TestCase):
    def setUp(self):
        User.objects.create_user(username="lilia", password=PASSWORD)
        self.client = APIClient()

    def test_obtain_and_refresh_token(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "lilia", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

        refreshed = self.client.post(
            reverse("token_refresh"),
            {"refresh": response.data["refresh"]},
            format="json",
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn("access", refreshed.data)

    def test_wrong_password_is_rejected(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "lilia", "password": "faux"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)


class DocsTests(TestCase):
    def test_schema_and_swagger_are_served(self):
        self.assertEqual(self.client.get(reverse("schema")).status_code, 200)
        self.assertEqual(self.client.get(reverse("swagger-ui")).status_code, 200)
