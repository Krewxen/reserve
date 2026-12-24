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
    def test_only_one_reservation(self):
        users = [User.objects.create_user(username=name) for name in ["one", "two"]]
        device = Equipment.objects.create(code="TV", name="Тепловизор", category="thermal",
                                          location="Склад", description="Съёмка")
        start = (timezone.now() + timedelta(days=1)).replace(second=0, microsecond=0)
        data = {"start": start, "end": start + timedelta(hours=1), "purpose": "Осмотр"}
        barrier = Barrier(2)

        def try_booking(user):
            try:
                barrier.wait(timeout=5)
                reserve(user, device.pk, data)
                return "created"
            except Conflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(try_booking, users))
        self.assertCountEqual(outcomes, ["created", "conflict"])
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(Event.objects.count(), 1)
