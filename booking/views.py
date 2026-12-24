from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Q
from django.http import Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from . import services
from .assistant import suggest
from .forms import BookingForm, EquipmentForm, Slots
from .models import Booking, Equipment

DB_ERROR = "База данных временно недоступна. Повторите попытку."


def manager_only(view):
    @login_required
    @wraps(view)
    def protected(request, *args, **kwargs):
        if not request.user.is_staff:
            return HttpResponseForbidden("Для этого действия нужны права ответственного.")
        return view(request, *args, **kwargs)
    return protected


def visible_bookings(user):
    rows = Booking.objects.select_related("owner", "equipment")
    return rows if user.is_staff else rows.filter(owner=user)


def initial_slots():
    start = (timezone.localtime() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    return {"start": start, "end": start + timedelta(hours=2)}


def query_args(start, end, purpose=""):
    return urlencode({"start": timezone.localtime(start).strftime("%Y-%m-%dT%H:%M"),
                      "end": timezone.localtime(end).strftime("%Y-%m-%dT%H:%M"),
                      "purpose": purpose})


@login_required
@require_GET
def catalog(request):
    params = request.GET
    text = params.get("q", "").strip()[:80]
    category = params.get("category", "")
    task = params.get("task", "").strip()[:240]
    info = ""
    if task:
        category, label, period = suggest(task)
        if label:
            info = f"По описанию подходят {label.lower()}. "
        else:
            info = "Уточните задачу или выберите категорию вручную. "
        if period:
            slots = Slots({"start": period[0], "end": period[1]})
            info += "Время взято из запроса."
        else:
            slots = Slots(initial=initial_slots())
            info += "Укажите время вручную."
        text = ""
    elif "start" in params or "end" in params:
        slots = Slots(params)
    else:
        slots = Slots(initial=initial_slots())
    rows = Equipment.objects.filter(archived=False)
    if text:
        rows = rows.filter(Q(code__icontains=text) | Q(name__icontains=text) | Q(location__icontains=text))
    if category in Equipment.Category.values:
        rows = rows.filter(category=category)
    free_only = params.get("free") == "1"
    if slots.is_bound and not slots.is_valid():
        interval = None
    else:
        data = slots.cleaned_data if slots.is_bound else slots.initial
        interval = data["start"], data["end"]
    devices = []
    for device in rows:
        device.busy = interval and services.overlaps(device, *interval).exists()
        if free_only and device.busy:
            continue
        device.args = query_args(*interval, task) if interval else ""
        devices.append(device)
    return render(request, "catalog.html", {"devices": devices, "slots": slots, "q": text,
        "category": category, "categories": Equipment.Category.choices, "free": free_only,
        "task": task, "info": info, "interval": interval})


@login_required
@require_GET
def availability(request, pk):
    device = get_object_or_404(Equipment, pk=pk, archived=False)
    slots = Slots(request.GET)
    if not slots.is_valid():
        return JsonResponse({"error": "Проверьте начало и окончание."}, status=400)
    free = not services.overlaps(device, slots.cleaned_data["start"], slots.cleaned_data["end"]).exists()
    return JsonResponse({"available": free})


@login_required
@require_http_methods(["GET", "POST"])
def make_booking(request, pk, edit=False):
    if edit:
        booking = get_object_or_404(Booking.objects.select_related("equipment"), pk=pk, owner=request.user)
        device = booking.equipment
        if not booking.editable:
            messages.error(request, "Изменить можно только ожидающую заявку до начала работ.")
            return redirect("detail", pk=pk)
        initial = {"start": booking.start, "end": booking.end, "purpose": booking.purpose, "version": booking.version}
    else:
        booking = None
        device = get_object_or_404(Equipment, pk=pk, archived=False)
        initial = initial_slots()
        if "start" in request.GET and "end" in request.GET:
            requested = Slots(request.GET)
            if requested.is_valid():
                initial = requested.cleaned_data
        initial["purpose"] = request.GET.get("purpose", "")[:240]
    form = BookingForm(request.POST if request.method == "POST" else None, initial=initial)
    alternatives = []
    if request.method == "POST" and form.is_valid():
        try:
            result = services.reserve(request.user, device.pk, form.cleaned_data, booking.pk if edit else None)
        except services.Conflict as exc:
            form.add_error(None, str(exc))
            start, end = form.cleaned_data["start"], form.cleaned_data["end"]
            if services.overlaps(device, start, end, booking.pk if edit else None).exists():
                alternatives = services.alternatives(device, start, end, booking.pk if edit else None)
        except (Booking.DoesNotExist, Equipment.DoesNotExist):
            raise Http404
        except DatabaseError:
            form.add_error(None, DB_ERROR)
        else:
            messages.success(request, "Изменения сохранены." if edit else "Заявка отправлена на рассмотрение.")
            return redirect("detail", pk=result.pk)
    schedule = device.booking_set.filter(status__in=Booking.ACTIVE, end__gt=timezone.now()).order_by("start")[:6]
    return render(request, "booking.html", {"device": device, "form": form, "edit": edit,
        "schedule": schedule, "alternatives": alternatives})


@login_required
@require_GET
def bookings(request):
    rows = visible_bookings(request.user)
    tab = request.GET.get("tab", "active")
    if tab == "archive":
        rows = rows.exclude(status__in=Booking.ACTIVE, end__gt=timezone.now())
    else:
        rows = rows.filter(status__in=Booking.ACTIVE, end__gt=timezone.now())
    status = request.GET.get("status", "")
    if status in Booking.Status.values:
        rows = rows.filter(status=status)
    return render(request, "bookings.html", {"rows": rows, "tab": tab, "status": status,
                                            "statuses": Booking.Status.choices})


@login_required
@require_GET
def detail(request, pk):
    row = get_object_or_404(visible_bookings(request.user), pk=pk)
    return render(request, "detail.html", {"row": row, "events": row.events.select_related("actor")})


@login_required
@require_POST
def action(request, pk):
    row = get_object_or_404(visible_bookings(request.user), pk=pk)
    command = request.POST.get("action")
    if (command == "cancel" and row.owner_id != request.user.pk) or (
            command in {"approve", "reject"} and not request.user.is_staff):
        return HttpResponseForbidden("Недостаточно прав.")
    reason = request.POST.get("reason", "").strip()
    if len(reason) > 240:
        messages.error(request, "Пояснение должно быть не длиннее 240 символов.")
    else:
        try:
            services.transition(request.user, pk, request.POST.get("version", ""), command, reason)
        except services.Conflict as exc:
            messages.error(request, str(exc))
        except DatabaseError:
            messages.error(request, DB_ERROR)
        else:
            messages.success(request, "Состояние заявки обновлено.")
    return redirect("detail", pk=pk)


@manager_only
@require_http_methods(["GET", "POST"])
def device_form(request, pk=None):
    item = get_object_or_404(Equipment, pk=pk, archived=False) if pk else None
    form = EquipmentForm(request.POST if request.method == "POST" else None, instance=item)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if pk and not Equipment.objects.filter(pk=pk, archived=False).exists():
                    raise services.Conflict("Прибор уже выведен из каталога.")
                form.save()
        except services.Conflict as exc:
            form.add_error(None, str(exc))
        except IntegrityError:
            form.add_error("code", "Такой инвентарный номер уже существует.")
        except DatabaseError:
            form.add_error(None, DB_ERROR)
        else:
            messages.success(request, "Карточка прибора сохранена.")
            return redirect("catalog")
    return render(request, "equipment.html", {"form": form, "item": item})


@manager_only
@require_POST
def archive(request, pk):
    get_object_or_404(Equipment, pk=pk, archived=False)
    try:
        services.archive(pk)
    except services.Conflict as exc:
        messages.error(request, str(exc))
    except DatabaseError:
        messages.error(request, DB_ERROR)
    else:
        messages.success(request, "Прибор перенесён в архив.")
    return redirect("catalog")


def error_page(request, exception=None, status=404):
    titles = {403: "Доступ ограничен", 404: "Страница недоступна", 500: "Не удалось выполнить запрос"}
    return render(request, "error.html", {"title": titles[status]}, status=status)
