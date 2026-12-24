from secrets import token_urlsafe

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings


class Accounts(TestCase):
    def setUp(self):
        password = token_urlsafe(18)
        self.data = {"first_name": "Иван Петров", "username": "Ivan",
                     "password1": password, "password2": password}

    def test_registration_hash_and_role(self):
        self.data["is_staff"] = True
        self.assertRedirects(self.client.post("/register/", self.data), "/login/")
        user = User.objects.get(username="ivan")
        self.assertTrue(user.check_password(self.data["password1"]))
        self.assertNotEqual(user.password, self.data["password1"])
        self.assertFalse(user.is_staff)

    def test_duplicate_login(self):
        self.client.post("/register/", self.data)
        self.data["username"] = "IVAN"
        self.assertContains(self.client.post("/register/", self.data), "логин уже занят")
        self.assertEqual(User.objects.count(), 1)

    def test_weak_empty_and_mismatched_password(self):
        for one, two in [("", ""), ("1" * 6, "1" * 6), (self.data["password1"], "different")]:
            self.client.post("/register/", {**self.data, "password1": one, "password2": two})
            self.assertFalse(User.objects.exists())

    def test_invalid_username(self):
        self.client.post("/register/", {**self.data, "username": "a@b"})
        self.assertFalse(User.objects.exists())

    def test_login_and_logout(self):
        self.client.post("/register/", self.data)
        self.assertRedirects(self.client.post("/login/", {"username": "ivan", "password": self.data["password1"]}), "/")
        self.assertContains(self.client.get("/"), "Иван Петров")
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        self.assertRedirects(self.client.post("/logout/"), "/login/")
        self.assertRedirects(self.client.get("/bookings/"), "/login/?next=/bookings/")

    def test_wrong_password(self):
        self.client.post("/register/", self.data)
        self.client.post("/login/", {"username": "ivan", "password": "invalid"})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_anonymous_access(self):
        for url in ("/", "/bookings/", "/bookings/1/", "/equipment/1/book/", "/api/equipment/1/availability/"):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/register/", self.data).status_code, 403)

    @override_settings(DEMO=False)
    def test_demo_disabled(self):
        self.assertEqual(self.client.post("/demo/manager/").status_code, 404)

    @override_settings(DEMO=True)
    def test_demo_only_loopback(self):
        User.objects.create_user(username="manager", is_staff=True)
        self.assertEqual(self.client.post("/demo/manager/", REMOTE_ADDR="192.0.2.1").status_code, 404)
        self.assertRedirects(self.client.post("/demo/manager/"), "/")
