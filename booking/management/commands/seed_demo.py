from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from booking.models import Booking, Equipment, Event


INVENTORY = [
    ("ТВ-01", "Тепловизор Compact", "thermal", "Лаборатория 1", "Поиск теплопотерь и нагрева оборудования."),
    ("ТВ-02", "Тепловизор Pro", "thermal", "Лаборатория 1", "Термограммы фасадов и обследование труб."),
    ("ДМ-01", "Лазерный дальномер", "range", "Склад А", "Обмер помещений и расчёт площади."),
    ("СТ-01", "Сетевой тестер", "network", "Склад Б", "Диагностика кабельных линий Ethernet."),
    ("ММ-01", "Цифровой мультиметр", "electric", "Лаборатория 2", "Измерение напряжения, сопротивления и тока."),
    ("ДМ-02", "Дальномер Long", "range", "Склад А", "Замеры расстояний на открытых площадках."),
]


class Command(BaseCommand):
    help = "Заполнить пустую демонстрационную базу учебными данными."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEMO:
            raise CommandError("Для учебной базы установите RESERVE_DEMO=1.")
        if Equipment.objects.exists() or User.objects.exists():
            self.stdout.write("Учебные данные уже существуют.")
            return
        for username, name, staff in [
            ("anna", "Анна Волкова", False), ("igor", "Игорь Орлов", False),
            ("manager", "Олег Смирнов", True),
        ]:
            User.objects.create_user(username=username, first_name=name, is_staff=staff)
        for code, name, category, location, description in INVENTORY:
            Equipment.objects.create(code=code, name=name, category=category, location=location, description=description)
        start = (timezone.localtime() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        owner = User.objects.get(username="igor")
        b = Booking.objects.create(equipment=Equipment.objects.get(code="ТВ-01"), owner=owner, start=start,
                                   end=start + timedelta(hours=2), purpose="Обследование складского помещения")
        Event.objects.create(booking=b, actor=owner, action="Заявка создана", detail=b.purpose)
        self.stdout.write("Созданы 3 пользователя, 6 приборов и 1 заявка.")
