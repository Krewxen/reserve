from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.db import DatabaseError, IntegrityError, transaction
from django.http import Http404
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST, require_http_methods

from .forms import Registration


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("catalog")
    form = Registration(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error("username", "Этот логин уже занят.")
        except DatabaseError:
            form.add_error(None, "Не удалось создать учётную запись. Повторите попытку.")
        else:
            messages.success(request, "Регистрация завершена. Войдите в свою учётную запись.")
            return redirect("login")
    return render(request, "registration/register.html", {"form": form})


@require_POST
def demo_login(request, role):
    if not settings.DEMO or request.META.get("REMOTE_ADDR") not in {"127.0.0.1", "::1"}:
        raise Http404
    if role not in {"anna", "igor", "manager"}:
        raise Http404
    try:
        user = User.objects.get(username=role, is_active=True)
    except User.DoesNotExist as exc:
        raise Http404 from exc
    login(request, user)
    return redirect("catalog")
