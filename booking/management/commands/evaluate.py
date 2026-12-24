from django.core.management.base import BaseCommand

from booking.assistant import classify, EXAMPLES


SAMPLES = [
    ("Оценить потери тепла у дверей", "thermal"),
    ("Найти холодные участки на фасаде", "thermal"),
    ("Термограмма щита", "thermal"),
    ("Проверить нагрев подшипника", "thermal"),
    ("Осмотреть теплоизоляцию чердака", "thermal"),
    ("Сколько метров до стены?", "range"),
    ("Сделать обмер коридора", "range"),
    ("Нужен лазер для измерения длины", "range"),
    ("Определить высоту комнаты", "range"),
    ("Замерить площадь склада", "range"),
    ("Протестировать кабель Ethernet", "network"),
    ("Проверить разъём RJ45", "network"),
    ("Найти обрыв витой пары", "network"),
    ("Проверить сетевую линию в офисе", "network"),
    ("Узнать, где пропала сеть", "network"),
    ("Замерить напряжение аккумулятора", "electric"),
    ("Определить сопротивление провода", "electric"),
    ("Измерить ток в цепи", "electric"),
    ("Проверить заряд батарейки", "electric"),
    ("Нужен прибор для проверки вольтажа", "electric"),
    ("Забрать стул из кабинета", None),
    ("Записаться на встречу", None),
    ("Завтра с 10 до 12 нужен прибор", None),
    ("Нужно окрасить стену", None),
]


class Command(BaseCommand):
    help = "Проверить классификатор на отдельном наборе из 24 учебных фраз."

    def handle(self, *args, **options):
        expected = set().union(*EXAMPLES.values())
        correct = 0
        for text, label in SAMPLES:
            if text.lower() in expected:
                raise ValueError("Проверочная фраза совпала с обучающей.")
            prediction = classify(text)
            correct += prediction == label
            self.stdout.write(f"{text}\t{label or '—'}\t{prediction or '—'}")
        self.stdout.write(f"Совпадений: {correct} из {len(SAMPLES)}")
