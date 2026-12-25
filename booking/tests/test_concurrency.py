from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.contrib.auth.models import User
from django.db import connections
from django.test import TransactionTestCase
from django.utils import timezone

from booking.models import Booking, Equipment, Event
from booking.services import Conflict, reserve


class ConcurrentRequests(TransactionTestCase):
    def setUp(self):
        self.users = [User.objects.create_user(username=name) for name in ["one", "two"]]
        self.device = Equipment.objects.create(code="TV", name="Тепловизор", category="thermal",
                                               location="Склад", description="Съёмка")
        self.start = (timezone.localtime() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)

    def period(self, offset):
        start = self.start + timedelta(hours=offset)
        return {"start": start, "end": start + timedelta(hours=2), "purpose": "Осмотр"}

    def submit_together(self, first, second):
        barrier = Barrier(2)

        def try_booking(pair):
            user, data = pair
            try:
                barrier.wait(timeout=5)
                reserve(user, self.device.pk, data)
                return "created"
            except Conflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(try_booking, zip(self.users, (first, second))))

    def test_only_one_reservation(self):
        outcomes = self.submit_together(self.period(0), self.period(0))
        self.assertCountEqual(outcomes, ["created", "conflict"])
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(Event.objects.count(), 1)

    def test_same_interval_after_existing_booking(self):
        reserve(self.users[0], self.device.pk, self.period(0))
        outcomes = self.submit_together(self.period(2), self.period(2))
        self.assertCountEqual(outcomes, ["created", "conflict"])
        self.assertEqual(Booking.objects.count(), 2)
        self.assertEqual(Event.objects.count(), 2)

    def test_concurrent_adjacent_intervals(self):
        outcomes = self.submit_together(self.period(0), self.period(2))
        self.assertEqual(outcomes, ["created", "created"])
        self.assertEqual(Booking.objects.count(), 2)
        self.assertEqual(Event.objects.count(), 2)
