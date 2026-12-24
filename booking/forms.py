from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta

from .models import Equipment


class Registration(UserCreationForm):
    first_name = forms.CharField(label="Имя и фамилия", max_length=80)

    class Meta:
        model = User
        fields = ["first_name", "username"]
        labels = {"username": "Логин"}
        help_texts = {"username": "Латиница, цифры и символы . _ -"}

    def clean_username(self):
        username = self.cleaned_data["username"].lower()
        if not username.isascii() or not all(c.isalnum() or c in "._-" for c in username):
            raise forms.ValidationError("Используйте латиницу, цифры и символы . _ -")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Этот логин уже занят.")
        return username


class EquipmentForm(forms.ModelForm):
    class Meta:
        model = Equipment
        fields = ["code", "name", "category", "location", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_code(self):
        return self.cleaned_data["code"].upper()


class Slots(forms.Form):
    start = forms.DateTimeField(label="Начало", widget=forms.DateTimeInput(
        format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local", "step": "60"}))
    end = forms.DateTimeField(label="Окончание", widget=forms.DateTimeInput(
        format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local", "step": "60"}))

    def clean(self):
        values = super().clean()
        start, end = values.get("start"), values.get("end")
        if not start or not end:
            return values
        now = timezone.now()
        if start <= now:
            self.add_error("start", "Выберите время в будущем.")
        elif start.second or start.microsecond or end.second or end.microsecond:
            self.add_error("end", "Укажите время с точностью до минуты.")
        elif end <= start:
            self.add_error("end", "Окончание должно быть позже начала.")
        elif end - start < timedelta(minutes=15) or end - start > timedelta(hours=24):
            self.add_error("end", "Допустимая длительность — от 15 минут до 24 часов.")
        elif end > now + timedelta(days=90):
            self.add_error("end", "Бронирование доступно на ближайшие 90 дней.")
        return values


class BookingForm(Slots):
    purpose = forms.CharField(label="Цель работы", max_length=240, widget=forms.Textarea(
        attrs={"rows": 3, "placeholder": "Например, проверка теплоизоляции фасада"}))
    version = forms.IntegerField(required=False, widget=forms.HiddenInput, min_value=1)


class DecisionForm(forms.Form):
    version = forms.IntegerField(min_value=1, max_value=2147483647)
    action = forms.ChoiceField(choices=[("approve", "Подтвердить"), ("reject", "Отклонить"), ("cancel", "Отменить")])
    reason = forms.CharField(max_length=240, required=False)
