from datetime import datetime
from unittest import TestCase
from zoneinfo import ZoneInfo

from booking.assistant import classify, parse_period


class Assistant(TestCase):
    def test_categories(self):
        cases = [
            ("Где уходит тепло из офиса?", "thermal"),
            ("Нужен лазер для обмера комнаты", "range"),
            ("Проверить витую пару", "network"),
            ("Замерить напряжение аккумулятора", "electric"),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(classify(text), expected)

    def test_unknown(self):
        for text in ("", "нужно", "забрать стул", "123"):
            self.assertIsNone(classify(text))

    def test_date_rollover(self):
        now = datetime(2026, 12, 31, 16, tzinfo=ZoneInfo("Europe/Moscow"))
        period = parse_period("Завтра с 10:30 до 12:45", now)
        self.assertEqual(period[0].strftime("%d.%m.%Y %H:%M"), "01.01.2027 10:30")
        self.assertEqual(period[1].hour, 12)

    def test_invalid_period(self):
        for text in ["31.02.2027 с 10 до 12", "Завтра с 25 до 26", "с 9 до 11",
                     "завтра и послезавтра с 10 до 12"]:
            self.assertIsNone(parse_period(text))
