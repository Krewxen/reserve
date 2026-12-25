from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from booking.models import Booking, Equipment, Event
from booking.services import overlaps, reserve


class Reservations(TestCase):
    def setUp(self):
        self.a = User.objects.create_user(username="first")
        self.b = User.objects.create_user(username="second")
        self.manager = User.objects.create_user(username="manager", is_staff=True)
        self.device = Equipment.objects.create(code="T1", name="Тепловизор", category="thermal",
                                               location="Склад", description="Тепловая съёмка")
        self.start = (timezone.localtime() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        self.end = self.start + timedelta(hours=2)
        self.url = f"/equipment/{self.device.pk}/book/"
        self.client.force_login(self.a)

    def data(self, start=None, end=None):
        return {"start": (start or self.start).strftime("%Y-%m-%dT%H:%M"),
                "end": (end or self.end).strftime("%Y-%m-%dT%H:%M"), "purpose": "Осмотр фасада"}

    def create(self):
        response = self.client.post(self.url, self.data())
        self.assertEqual(response.status_code, 302)
        return Booking.objects.get()

    def action(self, booking, action, reason=""):
        return self.client.post(f"/bookings/{booking.pk}/action/",
                                {"version": booking.version, "action": action, "reason": reason}, follow=True)

    def test_create_and_persist(self):
        row = self.create()
        self.assertEqual(row.owner, self.a)
        self.assertEqual(row.events.count(), 1)
        self.assertContains(self.client.get("/bookings/"), "Тепловизор")

    def test_owner_from_session(self):
        self.client.post(self.url, {**self.data(), "owner": self.b.pk, "status": "approved"})
        row = Booking.objects.get()
        self.assertEqual(row.owner, self.a)
        self.assertEqual(row.status, "pending")

    def test_foreign_booking(self):
        row = self.create()
        self.client.force_login(self.b)
        self.assertNotContains(self.client.get("/bookings/"), "Тепловизор")
        for suffix in ("", "edit/", "action/"):
            path = f"/bookings/{row.pk}/{suffix}"
            response = self.client.post(path, self.data()) if suffix else self.client.get(path)
            self.assertEqual(response.status_code, 404)

    def test_foreign_decisions_are_blocked(self):
        row = self.create()
        for user, command, status in (
            (self.b, "cancel", 404),
            (self.b, "approve", 404),
            (self.b, "reject", 404),
            (self.manager, "cancel", 403),
        ):
            with self.subTest(user=user.username, command=command):
                self.client.force_login(user)
                response = self.action(row, command, "Проверка прав")
                self.assertEqual(response.status_code, status)
                row.refresh_from_db()
                self.assertEqual((row.status, row.version), ("pending", 1))
                self.assertEqual(row.events.count(), 1)

    def test_overlap(self):
        self.create()
        for start, end in [(self.start, self.end), (self.start - timedelta(minutes=30), self.start + timedelta(minutes=30)),
                           (self.start + timedelta(minutes=30), self.end + timedelta(minutes=30)),
                           (self.start - timedelta(hours=1), self.end + timedelta(hours=1))]:
            self.assertContains(self.client.post(self.url, self.data(start, end)), "уже занят")
        self.assertEqual(Booking.objects.count(), 1)

    def test_adjacent_allowed(self):
        self.create()
        self.assertEqual(self.client.post(self.url, self.data(self.end, self.end + timedelta(hours=1))).status_code, 302)
        self.assertEqual(Booking.objects.count(), 2)

    def test_edit_pending(self):
        row = self.create()
        data = self.data(self.start, self.end + timedelta(hours=1))
        self.client.post(f"/bookings/{row.pk}/edit/", {**data, "version": row.version})
        row.refresh_from_db()
        self.assertEqual(row.version, 2)
        self.assertEqual(row.events.count(), 2)

    def test_stale_edit(self):
        row = self.create()
        url = f"/bookings/{row.pk}/edit/"
        self.client.post(url, {**self.data(), "version": 1})
        self.assertContains(self.client.post(url, {**self.data(), "version": 1}), "уже изменилась")
        self.assertEqual(Event.objects.count(), 2)

    def test_approval_and_immutable_time(self):
        row = self.create()
        self.client.force_login(self.manager)
        self.action(row, "approve")
        row.refresh_from_db()
        self.assertEqual(row.status, "approved")
        self.assertTrue(overlaps(self.device, self.start, self.end).exists())
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(f"/bookings/{row.pk}/edit/").status_code, 302)

    def test_cancel_releases_slot(self):
        row = self.create()
        self.action(row, "cancel")
        row.refresh_from_db()
        self.assertEqual(row.status, "cancelled")
        self.assertFalse(overlaps(self.device, self.start, self.end).exists())
        self.assertContains(self.client.get("/bookings/?tab=archive"), "Отменена")

    def test_decision_version_from_http(self):
        row = self.create()
        self.client.force_login(self.manager)
        url = f"/bookings/{row.pk}/action/"
        self.client.post(url, {"version": "1", "action": "approve"})
        row.refresh_from_db()
        self.assertEqual((row.version, row.status), (2, "approved"))
        for value in ("1", "NaN", "", "-1"):
            self.client.post(url, {"version": value, "action": "reject", "reason": "Повтор"})
        row.refresh_from_db()
        self.assertEqual((row.version, row.status), (2, "approved"))
        self.assertEqual(row.events.count(), 2)

    def test_reject_reason_and_release(self):
        row = self.create()
        self.client.force_login(self.manager)
        self.assertContains(self.action(row, "reject"), "Укажите причину")
        self.action(row, "reject", "Прибор на поверке")
        row.refresh_from_db()
        self.assertEqual(row.status, "rejected")
        self.assertFalse(overlaps(self.device, self.start, self.end).exists())
        self.assertEqual(row.events.last().detail, "Прибор на поверке")

    def test_staff_rights(self):
        row = self.create()
        self.assertEqual(self.action(row, "approve").status_code, 403)
        self.assertEqual(self.client.get("/equipment/add/").status_code, 403)
        self.assertEqual(self.client.post(f"/equipment/{self.device.pk}/archive/").status_code, 403)

    def test_bad_dates(self):
        for data in [self.data(self.end, self.start), self.data(self.start, self.start),
                     self.data(self.start, self.start + timedelta(minutes=14)),
                     self.data(self.start, self.start + timedelta(days=2)),
                     self.data(self.start - timedelta(days=3), self.end),
                     self.data(self.start + timedelta(days=91), self.end + timedelta(days=91)),
                     {**self.data(), "start": "not a date"}, {**self.data(), "purpose": " "}]:
            self.assertEqual(self.client.post(self.url, data).status_code, 200)
        self.assertFalse(Booking.objects.exists())

    def test_schedule_privacy(self):
        self.create()
        self.client.force_login(self.b)
        self.assertNotContains(self.client.get(self.url), "Осмотр фасада")

    def test_rollback_on_event_failure(self):
        with patch("booking.services.record", side_effect=IntegrityError):
            self.assertContains(self.client.post(self.url, self.data()), "База данных временно недоступна")
        self.assertFalse(Booking.objects.exists())

    def test_database_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Booking.objects.create(owner=self.a, equipment=self.device, start=self.end, end=self.start)

    def test_filter_and_api(self):
        self.create()
        self.assertNotContains(self.client.get("/", {**self.data(), "free": 1}), "<h2>Тепловизор</h2>")
        url = f"/api/equipment/{self.device.pk}/availability/"
        self.assertEqual(self.client.get(url, self.data()).json(), {"available": False})
        self.assertEqual(self.client.get(url, {"start": "bad"}).status_code, 400)

    def test_archive_blocked_while_active(self):
        self.create()
        self.client.force_login(self.manager)
        self.assertContains(self.client.post(f"/equipment/{self.device.pk}/archive/", follow=True), "Сначала завершите")
        self.device.refresh_from_db()
        self.assertFalse(self.device.archived)

    def test_catalog_crud(self):
        self.client.force_login(self.manager)
        data = {"code": "D2", "name": "Дальномер", "category": "range", "description": "Обмер", "location": "Склад"}
        self.client.post("/equipment/add/", data)
        item = Equipment.objects.get(code="D2")
        self.client.post(f"/equipment/{item.pk}/edit/", {**data, "location": "Офис"})
        item.refresh_from_db()
        self.assertEqual(item.location, "Офис")
        self.client.post(f"/equipment/{item.pk}/archive/")
        self.assertEqual(self.client.get(f"/equipment/{item.pk}/book/").status_code, 404)

    def test_ai_search_no_write(self):
        response = self.client.get("/", {"task": "Завтра с 10 до 12 найти теплопотери"})
        self.assertContains(response, "тепловизоры")
        self.assertContains(response, self.start.strftime("%Y-%m-%dT%H:%M"))
        self.assertFalse(Booking.objects.exists())

    def test_catalog_does_not_copy_search_text_into_purpose(self):
        response = self.client.get("/", {"task": "Завтра с 10 до 12 найти теплопотери"})
        self.assertNotContains(response, "purpose=")
        self.assertNotContains(self.client.get(self.url, {"purpose": "Прежний интервал"}), "Прежний интервал")

    def test_catalog_queries_do_not_grow_per_item(self):
        with self.assertNumQueries(3):
            self.client.get("/")
        Equipment.objects.create(code="TV2", name="Другой прибор", category="thermal",
                                 location="Склад", description="Съёмка")
        with self.assertNumQueries(3):
            self.client.get("/")

    def test_availability_proposals_preserve_duration(self):
        self.create()
        response = self.client.post(self.url, self.data())
        self.assertContains(response, "Ближайшее свободное время")
        self.assertEqual(response.context["alternatives"], [(self.end, self.end + timedelta(hours=2))])
