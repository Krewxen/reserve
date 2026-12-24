from django.conf import settings
from django.db import models
from django.utils import timezone


class Equipment(models.Model):
    class Category(models.TextChoices):
        THERMAL = "thermal", "Тепловизоры"
        RANGE = "range", "Дальномеры"
        NETWORK = "network", "Сетевые тестеры"
        ELECTRIC = "electric", "Мультиметры"

    code = models.CharField("Инвентарный номер", max_length=20, unique=True)
    name = models.CharField("Название", max_length=80)
    category = models.CharField("Категория", max_length=16, choices=Category.choices)
    location = models.CharField("Место хранения", max_length=80)
    description = models.CharField("Описание", max_length=240)
    archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.name} · {self.code}"


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "На рассмотрении"
        APPROVED = "approved", "Подтверждена"
        REJECTED = "rejected", "Отклонена"
        CANCELLED = "cancelled", "Отменена"

    ACTIVE = (Status.PENDING, Status.APPROVED)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    equipment = models.ForeignKey(Equipment, on_delete=models.PROTECT)
    start = models.DateTimeField("Начало")
    end = models.DateTimeField("Окончание")
    purpose = models.CharField("Цель работы", max_length=240)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    version = models.PositiveIntegerField(default=1)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created", "-pk"]
        indexes = [models.Index(fields=["equipment", "status", "start"], name="booking_schedule")]
        constraints = [
            models.CheckConstraint(condition=models.Q(end__gt=models.F("start")), name="ordered_dates"),
            models.CheckConstraint(condition=models.Q(status__in=["pending", "approved", "cancelled", "rejected"]), name="valid_status"),
        ]

    @property
    def open(self):
        return self.status in self.ACTIVE and self.end > timezone.now()

    @property
    def editable(self):
        return self.status == self.Status.PENDING and self.start > timezone.now()

    @property
    def label(self):
        if self.end <= timezone.now() and self.status in self.ACTIVE:
            return "Завершена" if self.status == self.Status.APPROVED else "Срок истёк"
        return self.get_status_display()


class Event(models.Model):
    booking = models.ForeignKey(Booking, related_name="events", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=60)
    detail = models.CharField(max_length=500)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created", "pk"]
