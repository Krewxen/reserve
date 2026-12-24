"""Локальная классификация задач. Временные интервалы извлекаются отдельно."""
from collections import Counter
from datetime import datetime, timedelta
from math import sqrt
import re

from django.utils import timezone

from .models import Equipment


EXAMPLES = {
    "thermal": [
        "найти теплопотери через стены и окна", "обследовать фасад на утечку тепла",
        "тепловизор для диагностики отопления", "проверить где уходит тепло из помещения",
        "снять термограмму дома", "найти перегрев двигателя", "проверить теплоизоляцию крыши",
        "измерить температуру поверхности", "тепловое обследование здания",
    ],
    "range": [
        "измерить расстояние до стены", "обмерить комнату", "нужен лазерный дальномер",
        "узнать длину коридора", "замерить высоту потолка", "измерить площадь помещения",
        "снять размеры офиса", "определить габариты здания", "замер расстояний на объекте",
    ],
    "network": [
        "проверить сетевой кабель", "проверка витой пары", "найти обрыв линии ethernet",
        "диагностика локальной сети", "протестировать сетевую розетку", "сетевой тестер",
        "проверить провод rj45", "проверить соединение с роутером", "проверить интернет кабель",
    ],
    "electric": [
        "измерить напряжение в розетке", "проверить сопротивление цепи", "нужен мультиметр",
        "измерить силу тока", "прозвонить предохранитель", "проверка аккумулятора",
        "измерить напряжение батарейки", "проверить электрическую цепь", "измерить вольтаж блока питания",
    ],
}


def features(text):
    words = re.findall(r"[а-яa-z0-9]+", text.lower().replace("ё", "е"))
    vector = Counter()
    for word in words:
        if len(word) < 3 or word in {"нужен", "нужно", "завтра", "сегодня", "для", "проверить", "измерить"}:
            continue
        vector[word] += 2
        vector["prefix:" + word[:3]] += 2
        for pos in range(len(word) - 2):
            vector[word[pos:pos + 3]] += 1
    return vector


def normalize(vector):
    length = sqrt(sum(v * v for v in vector.values()))
    return {k: v / length for k, v in vector.items()}


def train():
    centroids = {}
    for category, examples in EXAMPLES.items():
        total = Counter()
        for example in examples:
            total.update(normalize(features(example)))
        centroids[category] = normalize(total)
    return centroids


CENTROIDS = train()


def classify(text):
    vector = normalize(features(text))
    scores = {
        category: sum(value * weights.get(term, 0) for term, value in vector.items())
        for category, weights in CENTROIDS.items()
    }
    best, second = sorted(scores, key=scores.get, reverse=True)[:2]
    if scores[best] < 0.075 or scores[best] - scores[second] < 0.025:
        return None
    return best


TIME_SPAN = re.compile(
    r"(?:\bс\s*)?(\d{1,2})(?::(\d{2}))?\s*(?:до|[-–—])\s*(\d{1,2})(?::(\d{2}))?(?![\d:])"
)


def parse_period(text, now=None):
    """Распознаёт явно заданную дату и два времени. Ввод проверяется формой Slots."""
    now = now or timezone.localtime()
    dates = re.findall(r"(?<!\d)(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?(?!\d)", text)
    days = re.findall(r"\b(?:сегодня|завтра|послезавтра)\b", text.lower())
    matches = TIME_SPAN.findall(text.lower())
    if len(days) + len(dates) != 1 or len(matches) != 1:
        return None
    try:
        if days:
            day = now.date() + timedelta(days={"сегодня": 0, "завтра": 1, "послезавтра": 2}[days[0]])
        else:
            d, m, y = dates[0]
            day = datetime(int(y or now.year), int(m), int(d)).date()
        h1, m1, h2, m2 = matches[0]
        start = datetime(day.year, day.month, day.day, int(h1), int(m1 or 0), tzinfo=now.tzinfo)
        end = datetime(day.year, day.month, day.day, int(h2), int(m2 or 0), tzinfo=now.tzinfo)
    except ValueError:
        return None
    return start, end


def suggest(text):
    category = classify(text)
    label = Equipment.Category(category).label if category else None
    return category, label, parse_period(text)
