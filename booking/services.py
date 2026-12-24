from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Booking, Equipment, Event


class Conflict(Exception):
    """Ожидаемый отказ в изменении данных."""


def overlaps(equipment, start, end, exclude=None):
    rows = Booking.objects.filter(
        equipment=equipment, status__in=Booking.ACTIVE, start__lt=end, end__gt=start,
    )
    if exclude is not None:
        rows = rows.exclude(pk=exclude)
    return rows


def alternatives(equipment, start, end, exclude=None):
    duration = end - start
    limit = min(start + timedelta(days=7), timezone.now() + timedelta(days=90))
    items = Booking.objects.filter(equipment=equipment, status__in=Booking.ACTIVE,
                                   end__gt=start, start__lt=limit).exclude(pk=exclude).order_by("start")
    slots = []
    cursor = start
    for other in items:
        if cursor + duration <= other.start:
            slots.append((cursor, cursor + duration))
            if len(slots) == 3:
                return slots
        cursor = max(cursor, other.end)
    if cursor + duration <= limit:
        slots.append((cursor, cursor + duration))
    return slots


def record(booking, actor, action, detail):
    Event.objects.create(booking=booking, actor=actor, action=action, detail=detail)


def verify_version(booking, version):
    if version != booking.version:
        raise Conflict("Заявка уже изменилась. Откройте её заново.")


@transaction.atomic
def reserve(actor, equipment_id, values, booking_id=None):
    equipment = Equipment.objects.get(pk=equipment_id)
    if equipment.archived:
        raise Conflict("Прибор выведен из каталога.")
    if booking_id:
        booking = Booking.objects.get(pk=booking_id, owner=actor, equipment=equipment)
        verify_version(booking, values.get("version"))
        if not booking.editable:
            raise Conflict("Изменить можно только ожидающую заявку до начала работ.")
        booking.version += 1
    else:
        booking = Booking(owner=actor, equipment=equipment)
    start, end = values["start"], values["end"]
    if start <= timezone.now():
        raise Conflict("Время начала уже прошло. Выберите новый интервал.")
    if overlaps(equipment, start, end, booking_id).exists():
        raise Conflict("Прибор уже занят в этот период. Выберите другое время.")
    booking.start, booking.end, booking.purpose = start, end, values["purpose"]
    booking.save()
    period = f"{timezone.localtime(start):%d.%m.%Y %H:%M} – {timezone.localtime(end):%d.%m.%Y %H:%M}"
    record(booking, actor, "Заявка изменена" if booking_id else "Заявка создана",
           f"{period}. {booking.purpose}")
    return booking


@transaction.atomic
def transition(actor, booking_id, version, action, reason):
    booking = Booking.objects.get(pk=booking_id)
    verify_version(booking, version)
    if not booking.open:
        raise Conflict("Эта заявка уже закрыта.")
    if action == "cancel" and booking.owner_id == actor.pk:
        status, label = Booking.Status.CANCELLED, "Отмена"
    elif action in {"approve", "reject"} and actor.is_staff and booking.status == Booking.Status.PENDING:
        if action == "reject" and not reason:
            raise Conflict("Укажите причину отказа.")
        status, label = (Booking.Status.APPROVED, "Подтверждение") if action == "approve" else (Booking.Status.REJECTED, "Отказ")
    else:
        raise Conflict("Действие недоступно для этой заявки.")
    booking.status = status
    booking.version += 1
    booking.save(update_fields=["status", "version"])
    record(booking, actor, label, reason or booking.get_status_display())


@transaction.atomic
def archive(equipment_id):
    equipment = Equipment.objects.get(pk=equipment_id)
    if equipment.booking_set.filter(status__in=Booking.ACTIVE, end__gt=timezone.now()).exists():
        raise Conflict("Сначала завершите или отмените активные бронирования.")
    equipment.archived = True
    equipment.save(update_fields=["archived"])
